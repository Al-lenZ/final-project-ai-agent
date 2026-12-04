"""Select a verified single-node NCCL transport before model loading.

Fallback flags are documented by NVIDIA. This is a mechanics trial; transport
fallback performance must not be presented as a native-interconnect benchmark.
"""
import argparse
import json
import os
from pathlib import Path
import shlex
import signal
import subprocess
import sys

PROFILES = [
    # Matches ~/bridge_qwen3_2b.sh and ~/libero_qwen3_2b.sh, lines 19-20.
    ('babel_scripts', {'NCCL_SHM_DISABLE': '1', 'NCCL_P2P_LEVEL': 'NVL'}),
    ('native', {}),
    ('socket_only', {'NCCL_IB_DISABLE': '1', 'NCCL_P2P_DISABLE': '1', 'NCCL_SHM_DISABLE': '1',
                        'NCCL_CUMEM_ENABLE': '0', 'NCCL_CUMEM_HOST_ENABLE': '0',
                        'NCCL_NET': 'Socket', 'NCCL_SOCKET_IFNAME': 'lo'}),
]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--world-size', type=int, choices=(2, 8), default=8)
    parser.add_argument('--gpu-kind', choices=('L40S', 'A6000', 'H100'), default='L40S')
    parser.add_argument('--compare-all', action='store_true')
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[2]
    job = os.environ['SLURM_JOB_ID']
    restart = os.environ.get('SLURM_RESTART_COUNT', '0')
    logdir = root / f'.runtime/logs/nccl-{job}-{restart}'
    logdir.mkdir(parents=True, exist_ok=True)
    results = []
    selected = None
    selected_overrides = None
    for name, overrides in PROFILES:
        env = dict(os.environ, **overrides)
        env.update(NCCL_DEBUG='INFO', NCCL_DEBUG_SUBSYS='INIT,ENV,GRAPH,NET,SHM,P2P,ALLOC',
                   NCCL_DEBUG_FILE=str(logdir / (name + '.%h.%p.log')),
                   TRAIN_NCCL_PROFILE=name, TORCH_NCCL_ASYNC_ERROR_HANDLING='1')
        command = [str(Path(sys.executable).parent / 'torchrun'), '--standalone', '--nnodes=1',
                   f'--nproc_per_node={args.world_size}', '-m', 'training.babel.gpu_preflight', '--distributed',
                   '--world-size', str(args.world_size), '--gpu-kind', args.gpu_kind]
        timed_out = False
        with (logdir / (name + '.launcher.log')).open('wb') as log:
            proc = subprocess.Popen(command, env=env, stdout=log, stderr=subprocess.STDOUT,
                                    cwd=root, start_new_session=True)
            try:
                code = proc.wait(timeout=240)
            except subprocess.TimeoutExpired:
                timed_out = True
                os.killpg(proc.pid, signal.SIGTERM)
                try:
                    proc.wait(timeout=15)
                except subprocess.TimeoutExpired:
                    os.killpg(proc.pid, signal.SIGKILL); proc.wait()
                code = proc.returncode
        result = {'profile': name, 'overrides': overrides, 'exit_code': code, 'timed_out': timed_out}
        results.append(result)
        print(json.dumps(result), flush=True)
        if code == 0 and selected is None:
            selected, selected_overrides = name, overrides
        dest = root / f'results/training_v1/nccl-profiles-{job}-{restart}.json'
        dest.write_text(json.dumps({'world_size': args.world_size, 'attempts': results,
                                   'selected': selected}, indent=2))
        if code == 0 and not args.compare_all:
            break
    if selected is None:
        raise RuntimeError('NCCL failed all bounded profiles; inspect saved native logs before another retry')
    # Training uses the first successful profile, even when diagnostic comparisons
    # subsequently test other profiles. The full comparison remains in the report.
    exported = {**selected_overrides, 'TRAIN_NCCL_PROFILE': selected, 'NCCL_DEBUG': 'INFO',
                'NCCL_DEBUG_FILE': str(logdir / 'training.%h.%p.log'),
                'TORCH_NCCL_ASYNC_ERROR_HANDLING': '1'}
    target = root / f'.runtime/training/nccl-env-{job}-{restart}.sh'
    target.write_text(''.join(f'export {key}={shlex.quote(value)}\n' for key,value in exported.items()))
    print(f'{args.world_size}_RANK_NCCL_VERIFIED_PROFILE=' + selected, flush=True)



if __name__ == '__main__':
    main()
