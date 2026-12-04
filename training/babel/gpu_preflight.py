"""Fail early on missing/unusable GPUs and check eight-rank NCCL before loading data."""
import argparse
from datetime import timedelta
import json
import os
from pathlib import Path
import socket
import subprocess


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--distributed', action='store_true')
    parser.add_argument('--world-size', type=int, choices=(2, 8), default=8)
    parser.add_argument('--gpu-kind', choices=('L40S', 'A6000', 'H100'), default='L40S')
    args = parser.parse_args()
    world = args.world_size
    label = 'eight' if world == 8 else 'two'
    assert os.environ.get('SLURM_JOB_ID'), 'Use only the authorized GPU allocation'
    import torch
    if not args.distributed:
        smi = subprocess.run(['nvidia-smi', '--query-gpu=uuid,name', '--format=csv,noheader'],
                             capture_output=True, text=True, timeout=30)
        assert smi.returncode == 0, f'nvidia-smi failed: {smi.stderr} {smi.stdout}'
        devices = [line.strip() for line in smi.stdout.splitlines() if line.strip()]
        assert len(devices) >= world, devices
        assert torch.cuda.device_count() == world, f'CUDA sees {torch.cuda.device_count()} GPUs, expected {world}'
        checked = []
        for index in range(world):
            with torch.cuda.device(index):
                assert args.gpu_kind in torch.cuda.get_device_name(index)
                assert torch.cuda.is_bf16_supported()
                x = torch.ones((16, 16), device=f'cuda:{index}', dtype=torch.bfloat16)
                assert (x @ x).float().mean().item() == 16
                torch.cuda.synchronize(index)
                checked.append(str(torch.cuda.get_device_properties(index).uuid))
        assert len(set(checked)) == world, 'GPU UUIDs must be distinct'
        report = {'stage': label + '_devices_passed', 'world_size': world, 'node': socket.gethostname(), 'uuids': checked}
    else:
        import torch.distributed as dist
        rank = int(os.environ['LOCAL_RANK'])
        assert int(os.environ['WORLD_SIZE']) == world and torch.cuda.device_count() == world
        assert args.gpu_kind in torch.cuda.get_device_name(rank)
        torch.cuda.set_device(rank)
        dist.init_process_group('nccl', timeout=timedelta(seconds=120), device_id=torch.device('cuda', rank))
        try:
            x = torch.tensor([rank + 1.0], device=f'cuda:{rank}')
            dist.all_reduce(x)
            assert x.item() == world * (world + 1) / 2, 'Collective mismatch'
            uuids = [None] * world
            dist.all_gather_object(uuids, str(torch.cuda.get_device_properties(rank).uuid))
            assert len(set(uuids)) == world
            report = {'stage': label + '_rank_nccl_passed', 'world_size': world, 'node': socket.gethostname(), 'uuids': uuids,
                      'profile': os.environ.get('TRAIN_NCCL_PROFILE', 'unspecified'),
                      'torch': torch.__version__, 'cuda': torch.version.cuda, 'nccl': torch.cuda.nccl.version()}
            dist.barrier()
        finally:
            dist.destroy_process_group()
        if rank != 0:
            return
    suffix = os.environ.get('TRAIN_NCCL_PROFILE', 'native') if args.distributed else 'devices'
    dest = Path('results/training_v1') / f'gpu-preflight-{os.environ["SLURM_JOB_ID"]}-{report["stage"]}-{suffix}.json'
    dest.write_text(json.dumps(report, indent=2))
    print(json.dumps(report), flush=True)


if __name__ == '__main__':
    main()
