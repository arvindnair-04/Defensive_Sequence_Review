"""Retrospective sequence cards and a local, dependency-free review interface."""
from pathlib import Path
import json
import html
import numpy as np
import pandas as pd


def finite(value):
    return pd.notna(value) and np.isfinite(value)


def metres(value):
    return f'{value:.2f} m' if finite(value) else 'unavailable'


def response_flags(row):
    labels=[]
    for key,label in [('immediate_pressure_candidate','Approach-pressure candidate at reception'),('pressure_then_loss_candidate','Approach preceded loss'),('separation_gain_candidate','Nearest-defender separation increased')]:
        if pd.notna(row.get(key)) and bool(row[key]):labels.append(label)
    return labels


def build_sequence_cards(result):
    """One card per attempt. Evidence gaps and overlapping responses remain explicit."""
    p=result['passes'].set_index('pass_id',drop=False)
    r=result['responses'].set_index('pass_id')
    e=result['evidence_df'].set_index('pass_id')
    folder=Path(result['export_dir'])
    c=pd.read_csv(folder/'sequence_context.csv').set_index('pass_id')
    fh=result['fixed_horizons'];cards=[]
    for pid,row in p.iterrows():
        rr=r.loc[pid];ev=e.loc[pid];ctx=c.loc[pid]
        flags=response_flags(rr)
        next_action=str(row.next_action)
        follow=ctx.get('following_pass_id')
        if isinstance(follow,str) and follow in p.index:
            next_action+=f' ({p.loc[follow,"direction"].lower()} continuation)'
        gap_change=row.release_dm_gap_m-row.before_dm_gap_m
        shape=f'Nominal D–M gap at release: {metres(row.release_dm_gap_m)}; change from available pre-pass frame: {metres(gap_change)}.'
        opening=f'{row.pass_opening_stage}. {shape}'
        response='; '.join(flags) if flags else ('No selected response flag' if row.response_eligible else 'Response measurements unavailable')
        fixed=fh[fh.pass_id.eq(pid)&fh.horizon_seconds.eq(.5)]
        fixed_text='0.5 s response unavailable: next action, boundary or missing evidence.'
        if len(fixed) and bool(fixed.iloc[0].available):
            f=fixed.iloc[0]
            fixed_text=f'At 0.5 s: fixed-defender distance change {metres(f.fixed_defender_distance_change_m)}; receiver contribution {metres(f.receiver_contribution_m)}; defender contribution {metres(f.defender_contribution_m)}. Static clearance change: '+(f'{f.static_forward_clearance_change:+.2f}.' if finite(f.static_forward_clearance_change) else 'unavailable.')
        if bool(row.outcome_conflict):
            question='Which source link is disputed, and does the defensive interpretation depend on accepting it?'
        elif not bool(row.reception_supported):
            question='What can we describe about the shape without assuming that the proposed receiver controlled the ball?'
        elif bool(rr.get('pressure_then_loss_candidate',False)) and pd.notna(rr.get('pressure_then_loss_candidate')):
            question='What did the approaching defender and cover do before loss? Could the attacker have lost possession for another reason?'
        elif bool(row.controlled_central_progression):
            question='Which local gap or passing route deserves review, and how did the nearest defender and cover respond?'
        else:
            question='Which options remained available, and what alternative explains the next action?'
        previous=ctx.previous_pass_ids if pd.notna(ctx.previous_pass_ids) else 'No supported previous-pass link'
        offset=(row.reception_evidence_frame-row.arrival_frame)/10 if finite(row.get('reception_evidence_frame')) and finite(row.arrival_frame) else np.nan
        cards.append(dict(match_id=int(row.match_id),match_pass_id=row.match_pass_id,pass_id=pid,period=int(row.period),release_frame=int(row.release_frame),context_start=int(ctx.context_start),context_end=int(ctx.context_end),passer=row.passer_name,previous_pass_ids=previous,
            opening=opening,response=response,fixed_response=fixed_text,next_action=next_action,provider_outcome=row.provider_outcome,
            evidence_tier=ev.evidence_tier,supported_grid_settings=int(ev.support_scenarios),grid_settings=int(ev.total_scenarios),reception_status=row.reception_status,evidence_offset_seconds=offset,
            central_candidate=bool(row.controlled_central_progression),approach_at_reception=rr.get('immediate_pressure_candidate'),approach_preceded_loss=rr.get('pressure_then_loss_candidate'),separation_increased=rr.get('separation_gain_candidate'),
            response_eligible=bool(row.response_eligible),question=question,review_status='Not independently reviewed'))
    return pd.DataFrame(cards)


def make_review_page(result,cards):
    vb=result['viewer_bundle'];raw=vb['raw'];p=result['passes'].set_index('pass_id');card_lookup=cards.set_index('pass_id')
    selected=result['review_sample'].pass_id.tolist()
    # Familiar case studies are separate from the nonoverlapping review sample.
    demo_ids=[x for x in ['8_29','8_162','8_715','8_112'] if raw['match_id']==1886347 and x in p.index]
    ids=list(dict.fromkeys(selected+demo_ids));items=[]
    for pid in ids:
        card=card_lookup.loc[pid];row=p.loc[pid];frames=[]
        for frame in range(int(card.context_start),int(card.context_end)+1,2):
            g=vb['positions'](frame,int(row.period));players=[];ball=None
            for q in g.itertuples():
                if not np.isfinite([q.x,q.y]).all():continue
                if q.is_ball:
                    ball=[float(q.x),float(q.y),float(q.z) if pd.notna(q.z) else None];continue
                if pd.isna(q.player_id):continue
                players.append([float(q.x),float(q.y),int(q.player_id),str(vb['player_label'](q.player_id)),bool(q.team_id==raw['team_id']),str(vb['assignments'].get(q.player_id,'Unassigned')),bool(q.is_detected)])
            frames.append(dict(frame=frame,players=players,ball=ball))
        item=card.to_dict()
        item['pass_id'] = str(pid)
        for key,value in list(item.items()):
            if pd.isna(value):item[key]=None
            elif hasattr(value,'item'):item[key]=value.item()
        item.update(frames=frames,receiver=int(row.actual_next_player_id) if pd.notna(row.actual_next_player_id) else None,arrival=int(row.arrival_frame) if pd.notna(row.arrival_frame) else None,sampled=pid in selected,demo=pid in demo_ids)
        items.append(item)
    template=(Path(__file__).with_name('review_template.html')).read_text(encoding='utf-8')
    # JSON is embedded as data; escape closing tags even for unexpected source names.
    payload=json.dumps(dict(match_id=raw['match_id'],length=raw['pitch_length'],width=raw['pitch_width'],fps=10,items=items),allow_nan=False).replace('<','\\u003c')
    output=Path(result['export_dir'])/'Tracking_Review.html'
    output.write_text(template.replace('__PAYLOAD__',payload),encoding='utf-8')
    assert all(x['frames'] for x in items)
    return output


def write_review_index(output_root,match_results):
    links=''.join(f'<li><a href="{int(mid)}_{int(tid)}/Tracking_Review.html">Match {int(mid)} — {html.escape(str(name))}</a></li>' for mid,tid,name in match_results)
    page=f'<!doctype html><meta charset="utf-8"><title>Defensive Sequence Review</title><style>body{{font:18px system-ui;max-width:900px;margin:50px auto;line-height:1.6}}</style><h1>Defensive Sequence Review</h1><p>Choose a match. Review what opened, how the defence responded, what followed, and where the evidence is uncertain.</p><ul>{links}</ul><p>These are tracking reconstructions, not match video. The nonoverlapping review samples are purposeful; they cannot estimate population accuracy. Case studies are marked separately.</p>'
    path=Path(output_root)/'Review_Index.html';path.write_text(page,encoding='utf-8');return path
