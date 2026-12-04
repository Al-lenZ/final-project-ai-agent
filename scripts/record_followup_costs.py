"""Record cumulative estimates after verified termination; never reads credentials."""
import datetime as dt
import hashlib
import json
from pathlib import Path

from multitab.followup import BASE, DEST, PHASES


def main():
    prior=json.loads(Path('reports/supplement_v3/costs.json').read_text())
    cloud=Path('.runtime/aws_followup')
    state=json.loads((cloud/'instance.json').read_text())
    receipt=json.loads((cloud/'cleanup-receipt.json').read_text())
    assert state['state']=='terminated'
    assert receipt['terminated_instance_id']==state['instance_id']
    assert receipt['only_recorded_task_resources_deleted']
    proof=json.loads(Path('.runtime/followup/backup-verification.json').read_text())
    assert receipt['backup_archive_sha256']==proof['archive_sha256']
    amendment=json.loads(Path('data/followup_v4_budget_amendment.json').read_text())
    ceilings=amendment['current_cumulative_ceilings_usd']
    paths={phase:BASE/phase/'ledger.jsonl' for phase in PHASES}
    paths.update(probe=BASE/'probe/ledger.jsonl',
                 additional_glm_ai_review=Path('results/failure_ai_review_sail/ledger.jsonl'))
    phases={}
    for name,path in paths.items():
        rows=[json.loads(line) for line in path.read_text().splitlines() if line.strip()]
        phases[name]={'recorded_token_cost_usd':sum(r['cost'] for r in rows),'ledger_entries':len(rows)}
    sail_new=sum(p['recorded_token_cost_usd'] for p in phases.values())
    start=dt.datetime.fromisoformat(state['created_at'])
    end=dt.datetime.fromisoformat(receipt['termination_verified_utc'])
    hours=(end-start).total_seconds()/3600
    aws_new={'compute':hours*.4032,'gp3_120gb':hours*120*.08/(30*24),'public_ipv4':hours*.005}
    aws_new['subtotal']=sum(aws_new.values())
    cumulative={'sail':prior['sail_recorded_token_cost_usd']+sail_new,
                'aws':prior['aws_usd']['subtotal']+aws_new['subtotal']}
    assert all(cumulative[k]<=ceilings[k] for k in cumulative),'Recorded cumulative estimate exceeds authorization'
    result={'estimated_not_invoice':True,'new_sail_phases':phases,
            'new_sail_recorded_token_cost_usd':sail_new,'new_aws_usd':aws_new,
            'prior_supplemental_sail_usd':prior['sail_recorded_token_cost_usd'],
            'prior_supplemental_aws_estimated_usd':prior['aws_usd']['subtotal'],
            'cumulative_supplemental_estimates_usd':cumulative,'cumulative_ceilings_usd':ceilings,
            'original_project_approximately_205_sail_excluded_from_supplemental_budget':True,
            'launch_utc':state['created_at'],'termination_verified_utc':receipt['termination_verified_utc'],
            'lifetime_hours_upper_bound':hours,'cloud_cleanup_verified':True,
            'backup_archive_sha256':proof['archive_sha256'],
            'cleanup_receipt_sha256':hashlib.sha256((cloud/'cleanup-receipt.json').read_bytes()).hexdigest(),
            'limitations':prior['limitations'],
            'pricing_sources':{'sail':'reports/followup_v4/pricing.json',**prior['pricing_sources']}}
    DEST.mkdir(parents=True,exist_ok=True)
    (DEST/'costs.json').write_text(json.dumps(result,indent=2)+'\n')
    lines=['# Follow-up costs and cleanup','',
           'Recorded-token Sail estimates and conservative AWS lifetime estimates; not invoices.','',
           '| Phase | Sail estimate USD | Ledger entries |','|---|---:|---:|']
    lines += [f'| {name} | {r["recorded_token_cost_usd"]:.6f} | {r["ledger_entries"]} |' for name,r in phases.items()]
    lines += ['',f'This follow-up: Sail **${sail_new:.4f}**; AWS **${aws_new["subtotal"]:.4f}**.',
              f'Cumulative supplemental work, including v3: Sail **${cumulative["sail"]:.4f} / ${ceilings["sail"]}**; '
              f'AWS **${cumulative["aws"]:.4f} / ${ceilings["aws"]}**.',
              'The original project\'s approximately $205 Sail run is a separate earlier allocation.', '',
              f'AWS lifetime upper bound: {hours:.3f} hours, from launch through verified termination and disk deletion. '
              'Compute is $0.4032/hour; gp3 is 120 × $0.08/(30 × 24) per hour; public IPv4 is $0.005/hour.', '',
              'The full website grids and both separate 100-case AI reviews were audited and locally backed up before '
              'the recorded temporary instance, root volume, security group and SSH key pair were deleted. '
              'Sail/AWS keys stayed local. Cloud state and the verified raw-data archive remain git-ignored.', '',
              'The backup contains the measured raw data, provider usage, review replies, validated reviews and '
              'frozen source archive. Final cost and cleanup receipts were generated afterward and are linked '
              'by hashes in [costs.json](costs.json).', '',
              *['- '+x for x in result['limitations']], '']
    (DEST/'costs.md').write_text('\n'.join(lines))
    print(json.dumps({'cumulative_estimates_usd':cumulative,'ceilings_usd':ceilings,'cloud_cleanup_verified':True}))


if __name__=='__main__':main()
