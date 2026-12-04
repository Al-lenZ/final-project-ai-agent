"""Eight-rank BF16 LoRA mechanics pilot; no browser-success claim is made here."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import time

from training.sft_data import CompletionCollator, load_tokenized


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--data', required=True)
    parser.add_argument('--model', required=True)
    parser.add_argument('--out', required=True)
    parser.add_argument('--steps', type=int, default=10)
    parser.add_argument('--max-length', type=int, default=8192)
    parser.add_argument('--resume', default=None)
    parser.add_argument('--expected-world-size', type=int, choices=(2, 8), default=8)
    parser.add_argument('--gpu-kind', choices=('L40S', 'A6000', 'H100'), default='L40S')
    parser.add_argument('--save-steps', type=int, default=5)
    parser.add_argument('--result-name', choices=('first-result.json', 'resume-result.json'))
    args = parser.parse_args()
    assert os.environ.get('SLURM_JOB_ID'), 'A GPU Slurm allocation is required'
    assert int(os.environ.get('WORLD_SIZE', '0')) == args.expected_world_size, 'Unexpected torchrun world size'
    import torch
    import torch.distributed as dist
    from peft import LoraConfig, get_peft_model
    from safetensors.torch import load_file
    from transformers import AutoModelForCausalLM, AutoTokenizer, Trainer, TrainerCallback, TrainingArguments, set_seed
    set_seed(20261111)
    local_rank = int(os.environ['LOCAL_RANK'])
    torch.cuda.set_device(local_rank)
    assert args.gpu_kind in torch.cuda.get_device_name(local_rank)
    assert torch.cuda.is_bf16_supported()
    tokenizer = AutoTokenizer.from_pretrained(args.model, local_files_only=True)
    tokenizer.pad_token = tokenizer.pad_token or tokenizer.eos_token
    samples, audit = load_tokenized(args.data, tokenizer, args.max_length)
    assert audit['source_episodes'] >= 50, 'Wait for at least 50 qualified training trajectories'
    assert len(samples) >= 16, 'Need at least two global microbatches'
    assert audit['overlength_steps'] / audit['source_steps'] <= .25, 'Too many long steps; revisit context policy'
    model = AutoModelForCausalLM.from_pretrained(args.model, local_files_only=True,
                                                torch_dtype=torch.bfloat16, attn_implementation='sdpa')
    model.config.use_cache = False
    model = get_peft_model(model, LoraConfig(r=32, lora_alpha=64, lora_dropout=0.0,
                                            target_modules=['q_proj', 'k_proj', 'v_proj', 'o_proj',
                                                            'gate_proj', 'up_proj', 'down_proj'],
                                            task_type='CAUSAL_LM'))
    probe_name, parameter = next((n, p) for n, p in model.named_parameters() if 'lora_B' in n and p.requires_grad)
    class UpdateProbe(TrainerCallback):
        before = None

        def on_train_begin(self, args, state, control, **kwargs):
            # Called after checkpoint loading: resumed weights alone cannot pass this check.
            self.before = parameter.detach().float().cpu().clone()
            self.start_step = state.global_step

    probe = UpdateProbe()
    output = Path(args.out)
    trainer = Trainer(model=model, train_dataset=samples, callbacks=[probe],
        data_collator=CompletionCollator(tokenizer.pad_token_id),
        args=TrainingArguments(output_dir=str(output), max_steps=args.steps, per_device_train_batch_size=1,
            gradient_accumulation_steps=2, learning_rate=1e-4, warmup_steps=0, lr_scheduler_type='constant',
            bf16=True, gradient_checkpointing=True, gradient_checkpointing_kwargs={'use_reentrant': False},
            ddp_find_unused_parameters=False, logging_steps=1, save_steps=args.save_steps, save_total_limit=3,
            report_to=[], dataloader_num_workers=0, remove_unused_columns=False, seed=20261111,
            data_seed=20261111, optim='adamw_torch', save_safetensors=True))
    if args.resume:
        checkpoint = Path(args.resume)
        for name in ('trainer_state.json', 'optimizer.pt', 'scheduler.pt', 'adapter_model.safetensors'):
            assert (checkpoint / name).is_file(), f'Incomplete checkpoint: {name}'
        assert json.loads((checkpoint / 'trainer_state.json').read_text())['global_step'] < args.steps
    start = time.monotonic()
    result = trainer.train(resume_from_checkpoint=args.resume)
    assert trainer.state.global_step == args.steps
    after = parameter.detach().float().cpu()
    delta = float((after - probe.before).abs().max())
    assert delta > 0 and torch.isfinite(after).all(), 'No finite adapter update'
    assert torch.isfinite(torch.tensor(result.training_loss))
    checksum = hashlib.sha256(after.numpy().tobytes()).hexdigest()
    stat = {'rank': int(os.environ['RANK']), 'device': torch.cuda.get_device_name(),
            'peak_allocated_gib': torch.cuda.max_memory_allocated() / 2**30,
            'adapter_max_abs_change_this_run': delta, 'adapter_probe_sha256': checksum}
    ranks = [None] * dist.get_world_size()
    dist.all_gather_object(ranks, stat)
    assert len(ranks) == args.expected_world_size and len({s['adapter_probe_sha256'] for s in ranks}) == 1, 'DDP adapters diverged'
    trainer.save_model(str(output / 'adapter-final'))
    trainer.save_state()
    if trainer.is_world_process_zero():
        saved = load_file(str(output / 'adapter-final/adapter_model.safetensors'))
        # Safetensors keys are sorted; their first tensor need not be the first
        # module in model traversal. PEFT removes the adapter name on save.
        saved_probe = saved[probe_name.replace('.default.', '.')]
        assert torch.equal(saved_probe.float(), after), 'Saved adapter differs from trained adapter'
        tokenizer.save_pretrained(output / 'adapter-final')
        summary = {'stage': ('eight' if args.expected_world_size == 8 else 'two') + '_gpu_lora_mechanics_passed',
                   'world_size': args.expected_world_size, 'steps': trainer.state.global_step,
                   'start_step': probe.start_step,
                   'resume_from': args.resume, 'nccl_profile': os.environ.get('TRAIN_NCCL_PROFILE'), 'wall_s': time.monotonic() - start,
                   'loss': result.training_loss, 'ranks': ranks, 'data_audit': audit,
                   'limitations': 'This validates optimizer updates, DDP, checkpoint persistence and resume when specified; '
                                  'it does not establish improved browser task success.'}
        (output / (args.result_name or ('first-result.json' if args.steps == 10 else 'resume-result.json'))).write_text(json.dumps(summary, indent=2))
        print(f'{args.expected_world_size}_GPU_LORA_MECHANICS_PASSED', flush=True)
    dist.barrier()


if __name__ == '__main__':
    main()
