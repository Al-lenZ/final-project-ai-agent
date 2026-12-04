"""Fail closed before creating any paid resource for the Gemma experiment."""
from decimal import Decimal

MODEL = 'accounts/fireworks/models/gemma-4-31b-it'
PUBLISHED_HOURLY_USD = {'NVIDIA_H100_80GB': Decimal('8'), 'NVIDIA_H200_141GB': Decimal('8'), 'NVIDIA_B200_180GB': Decimal('13')}


def validate_plan(trainer, sampler=None, *, already_spent_usd=0, run_hours=0, allow_b200=False):
    if run_hours <= 0:
        raise ValueError('A bounded runtime is required before launch')
    rate=Decimal(0)
    for kind,shape in [('trainer',trainer),('sampler',sampler)]:
        if shape is None:continue
        if shape.get('baseModel')!=MODEL:
            raise ValueError('Do not silently replace the requested Gemma student')
        gpu=shape.get('acceleratorType')
        if gpu=='NVIDIA_B200_180GB' and not allow_b200:
            raise ValueError('B200 requires the explicit bounded-run authorization')
        if gpu not in PUBLISHED_HOURLY_USD:
            raise ValueError('B200/B300/unknown GPU configuration is not authorized')
        count=shape.get('acceleratorCount',0)*shape.get('nodeCount',1)
        if not isinstance(count,int) or count<1:
            raise ValueError('Missing GPU allocation size')
        if shape.get('validated') is not True:
            raise ValueError('A private configuration definition is not a validated training shape')
        rate+=PUBLISHED_HOURLY_USD[gpu]*count
    if allow_b200 and sampler:
        raise ValueError('The bounded B200 SFT launch must not create a sampler')
    ceiling=Decimal('52') if allow_b200 else (Decimal('24') if sampler else Decimal('16'))
    if rate>ceiling:
        raise ValueError('Resource bundle exceeds the selected economical hourly ceiling')
    planned=Decimal(str(already_spent_usd))+rate*Decimal(str(run_hours))
    if planned>Decimal('180'):
        raise ValueError('Reserve $20 of the $200 total for teardown/storage/accounting uncertainty')
    return {'hourly_usd':float(rate),'planned_total_usd':float(planned),'total_ceiling_usd':200,'cleanup_reserve_usd':20,'create_allowed_after_watchdog_installed':True}
