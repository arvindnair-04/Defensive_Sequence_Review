"""Reproducible submission figures and descriptive summaries, not causal scores."""
from pathlib import Path
import json,textwrap
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle,Circle


def metric_summary(frame,groups,metrics):
    records=[]
    for keys,g in frame.groupby(groups,dropna=False,observed=True):
        keys=keys if isinstance(keys,tuple) else (keys,)
        for metric in metrics:
            v=g[metric].dropna()
            records.append(dict(zip(groups,keys),metric=metric,n_sequences=len(g),n_valid=len(v),median=v.median(),q25=v.quantile(.25),q75=v.quantile(.75)))
    return pd.DataFrame(records)


def plot_cases(result,cards,destination):
    selected=[pid for pid in ['8_29','8_715','8_112'] if pid in set(cards.pass_id)]
    if int(result['passes'].match_id.iloc[0])!=1886347 or not selected:return
    vb=result['viewer_bundle'];raw=vb['raw'];p=result['passes'].set_index('pass_id');cards=cards.set_index('pass_id');L,W=raw['pitch_length'],raw['pitch_width']
    fig=plt.figure(figsize=(15,7.3),layout='constrained');grid=fig.add_gridspec(2,3,height_ratios=[1.25,1])
    labels={'8_29':'Central progression → shot','8_715':'Central progression → loss','8_112':'Proposed reception unresolved'}
    for i,pid in enumerate(selected):
        ax=fig.add_subplot(grid[0,i]);info=fig.add_subplot(grid[1,i]);row=p.loc[pid];card=cards.loc[pid];frame=int(row.arrival_frame)
        g=vb['positions'](frame,int(row.period));ax.set_facecolor('#f5faf6');ax.add_patch(Rectangle((-L/2,-W/2),L,W,fill=False,color='#83988c'));ax.plot([0,0],[-W/2,W/2],color='#83988c',lw=.8);ax.add_patch(Circle((0,0),9.15,fill=False,color='#83988c',lw=.8))
        for sign in [-1,1]:ax.add_patch(Rectangle((-L/2 if sign==-1 else L/2-16.5,-20.16),16.5,40.32,fill=False,color='#83988c',lw=.8))
        for q in g.itertuples():
            if q.is_ball:ax.scatter(q.x,q.y,c='#f6c343',edgecolor='black',s=45,zorder=5);continue
            own=q.team_id==raw['team_id'];ax.scatter(q.x,q.y,c='#246bb4' if own else '#d84b4b',marker='o' if own else '^',s=23,alpha=1 if q.is_detected else .35)
            if pd.notna(q.player_id):ax.annotate(vb['player_label'](q.player_id),(q.x,q.y),xytext=(3,3),textcoords='offset points',fontsize=6)
        target=g[g.player_id==row.actual_next_player_id]
        if len(target):ax.scatter(target.x,target.y,s=120,facecolors='none',edgecolors='#1e293b',lw=1.5)
        ax.set(xlim=(-L/2-1,L/2+1),ylim=(-W/2-1,W/2+1),aspect='equal');ax.axis('off');ax.set_title(f'{pid} · {labels[pid]}\nOwn goal ← · proposed arrival frame {frame}',fontsize=11)
        info.axis('off');parts=[('OPENING',row.pass_opening_stage),('RESPONSE',card.response),('NEXT LINKED ACTION',card.next_action),('EVIDENCE',card.evidence_tier)]
        y=.98
        for title,value in parts:
            info.text(.02,y,title,fontsize=8,color='#526780',fontweight='bold',va='top');wrapped=textwrap.fill(str(value),width=47);info.text(.02,y-.065,wrapped,fontsize=9,va='top');y-=.09+.053*(wrapped.count('\n')+1)
    fig.suptitle('Three sequences, three interpretations — no automatic blame or defensive-quality score',fontsize=14,fontweight='bold')
    fig.savefig(destination,dpi=170);plt.close(fig)


def generate_outputs(results,cards,output,figures,docs):
    output,figures,docs=Path(output),Path(figures),Path(docs)
    combined=output/'combined';combined.mkdir(parents=True,exist_ok=True);figures.mkdir(parents=True,exist_ok=True);docs.mkdir(parents=True,exist_ok=True)
    tables={key:pd.concat([r[key] for r in results],ignore_index=True) for key in ['passes','responses','fixed_horizons','sensitivity_df','evidence_df','review_sample']}
    coverage=pd.DataFrame([r['coverage_row'] for r in results]);cards=pd.concat(cards,ignore_index=True)
    for name,table in {**tables,'coverage':coverage,'sequence_cards':cards}.items():table.to_csv(combined/(name+'.csv'),index=False)
    p=tables['passes'];r=tables['responses'];f=tables['fixed_horizons'];e=tables['evidence_df'];sens=tables['sensitivity_df']
    fixed=metric_summary(f,['match_id','horizon_seconds'],['nearest_distance_change_m','fixed_defender_distance_change_m','receiver_contribution_m','defender_contribution_m','static_forward_clearance_change']);fixed.to_csv(combined/'fixed_horizon_summary.csv',index=False)
    # Joint match + release region comparison. The comparator is other forward completions.
    known=p[p.reception_supported&~p.outcome_conflict&p.provider_outcome.eq('successful')&p.direction.eq('Forward')&p.arrival_zone.isin(['Central pocket','Behind defence (central)','Other central','Wide'])].copy()
    known['destination_group']=np.where(known.controlled_central_progression,'Central progression candidate','Other forward destination')
    region=metric_summary(known,['match_id','release_pitch_third','destination_group'],['release_dm_gap_m']);region.to_csv(combined/'within_match_region_summary.csv',index=False)
    contrasts=[]
    for (mid,third),g in known.groupby(['match_id','release_pitch_third']):
        a=g.loc[g.controlled_central_progression,'release_dm_gap_m'].dropna();b=g.loc[~g.controlled_central_progression,'release_dm_gap_m'].dropna();enough=min(len(a),len(b))>=5
        contrasts.append(dict(match_id=mid,release_pitch_third=third,n_central=len(a),n_other_forward=len(b),difference_m=a.median()-b.median() if enough else np.nan,status='Descriptive comparison' if enough else 'Insufficient observations'))
    pd.DataFrame(contrasts).to_csv(combined/'within_match_region_contrasts.csv',index=False)
    # Selection uses the arrival-time approach flag, never subsequent possession loss.
    cohort=p.merge(r[['match_pass_id','immediate_pressure_candidate']],on='match_pass_id',validate='one_to_one')
    cohort=cohort[cohort.reception_supported&~cohort.outcome_conflict&cohort.immediate_pressure_candidate.eq(True)].copy()
    cohort.groupby(['match_id','release_pitch_third','next_action'],dropna=False).size().rename('n_sequences').reset_index().to_csv(combined/'approach_at_arrival_next_actions.csv',index=False)
    # This is a descriptive outcome distribution, not effectiveness or causal attribution.
    fig,axes=plt.subplots(1,2,figsize=(13,4.8),layout='constrained');x=np.arange(len(coverage));labels=coverage.match_id.astype(str)
    axes[0].bar(x,coverage.pass_attempts,color='#cdd8e7',label='All attempts');axes[0].bar(x,coverage.baseline_supported,color='#2868a9',label='Strict proximity support');axes[0].set(xticks=x,xticklabels=labels,ylabel='Attempt / link count',title='Evidence coverage by match');axes[0].legend(fontsize=8)
    ranges=[]
    for i,mid in enumerate(coverage.match_id):
        ss=sens[sens.match_id.eq(mid)&sens.variant_type.eq('baseline_grid')];base=int(coverage.loc[coverage.match_id.eq(mid),'central_progressions'].iloc[0]);lo=int(ss.central_progression_candidates.min());hi=int(ss.central_progression_candidates.max());axes[1].plot([i,i],[lo,hi],color='#94a9be',lw=8);axes[1].scatter(i,base,color='#bd5932',zorder=3);axes[1].annotate(f'{lo}–{hi}',(i,hi),xytext=(0,9),textcoords='offset points',ha='center');ranges.append(dict(match_id=int(mid),minimum=lo,maximum=hi,baseline=base))
    axes[1].set(xticks=x,xticklabels=labels,ylabel='Central progression candidates',title='Strict-grid range; orange = baseline');axes[1].margins(y=.2)
    fig.savefig(figures/'fig1_evidence_coverage.png',dpi=170);plt.close(fig)
    stable=int((e.central_progression_candidate&e.support_scenarios.eq(e.total_scenarios)).sum())
    checks=[]
    def check(name,value):checks.append(dict(check=name,passed=bool(value)))
    check('one card per attempt',len(cards)==len(p) and cards.match_pass_id.is_unique)
    check('all response keys match attempts',r.match_pass_id.is_unique and set(r.match_pass_id)==set(p.match_pass_id))
    check('fixed horizon keys unique',not f.duplicated(['match_pass_id','horizon_seconds']).any() and len(f)==3*len(p))
    v=f.dropna(subset=['fixed_defender_distance_change_m','receiver_contribution_m','defender_contribution_m'])
    check('fixed horizon decomposition adds up',np.allclose(v.fixed_defender_distance_change_m,v.receiver_contribution_m+v.defender_contribution_m))
    check('metric valid counts bounded',fixed.n_valid.le(fixed.n_sequences).all())
    check('unavailable intervals remain missing',f.loc[~f.available,['nearest_distance_change_m','static_forward_clearance_change']].isna().all().all())
    eligible=r.set_index('match_pass_id').pressure_then_loss_candidate.eq(True);central=p.set_index('match_pass_id').controlled_central_progression
    both=eligible&central;check('central progression never hides approach before loss',cards.set_index('match_pass_id').loc[both[both].index,'response'].str.contains('Approach preceded loss').all())
    check('conflicts remain flagged for review',p.loc[p.outcome_conflict,'review_required'].all())
    pd.DataFrame(checks).to_csv(combined/'submission_checks.csv',index=False)
    assert all(q['passed'] for q in checks),checks
    summary=dict(matches=len(coverage),pass_attempts=len(p),supported_links=int(p.reception_supported.sum()),central_candidates=int(p.controlled_central_progression.sum()),grid_stable_central_candidates=stable,review_sample_size=len(tables['review_sample']),fixed_05s_available=int(f[f.horizon_seconds.eq(.5)].available.sum()),strict_ranges=ranges,submission_checks=checks)
    (combined/'summary.json').write_text(json.dumps(summary,indent=2))
    lines=['# Reproduced results','',f"{summary['matches']} matches; {len(p)} opponent attempts; {summary['supported_links']} strict proximity-supported next-possession links; {summary['central_candidates']} central progression candidates; {stable} candidates supported throughout the strict sensitivity grid.",'','These are evidence counts, not classification accuracy. The review queue contains '+str(summary['review_sample_size'])+' nonoverlapping-within-match sampled sequences. Case studies are separately marked and may overlap.','',f"{summary['fixed_05s_available']} attempts have an observable 0.5-second response interval. Longer horizons select different subsets; metric-specific counts accompany every summary.",'','The figures and all numeric summaries are regenerated by `python run_evaluation.py`. The local review index links all processed matches. Raw tracking, per-sequence exports and HTML reconstructions are intentionally excluded from the submission ZIP.','', '## Interpretation','', 'Use the three stage cards to investigate a sequence and record an alternative explanation. An approach preceding a loss is not proof that pressure caused the loss. Central progression followed by a shot is a review lead, not automatic blame. Uncertain receptions remain uncertain.','', 'Within-match/region contrasts use other supported forward completions as the comparison group. Small groups are marked insufficient; there is no universal compactness or pressing-effectiveness conclusion.','', 'The approach-at-arrival cohort is selected without the subsequent outcome. Its next-action distribution is descriptive; it is not a trained or validated prediction model.']
    (docs/'RESULTS.md').write_text('\n'.join(lines),encoding='utf-8')
    return summary
