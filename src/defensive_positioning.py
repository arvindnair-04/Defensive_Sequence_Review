"""Reusable multi-match defensive positioning & reception response pipeline.

Built for the SkillCorner x PySport Analytics Cup 2.0 using SkillCorner Open Data
(2024/25 A-League) at pinned commit 4340d274572876239c154c90bc507a9b3250a656.
"""

from pathlib import Path
import gc
import hashlib
import json
from functools import lru_cache
from urllib.request import Request, urlopen
import time

import numpy as np
import pandas as pd

OPEN_DATA_MATCHES = {
    1886347: 'Auckland FC 2 - 0 Newcastle United Jets (2024-11-30)',
    1899585: 'Auckland FC 2 - 1 Wellington Phoenix (2024-12-07)',
    1925299: 'Brisbane Roar 0 - 1 Perth Glory (2024-12-21)',
    1953632: 'Central Coast Mariners 1 - 1 Melbourne City (2024-12-31)',
    1996435: 'Sydney FC 4 - 1 Adelaide United (2025-02-01)',
    2006229: 'Melbourne City 2 - 0 Macarthur FC (2025-03-07)',
    2011166: 'Wellington Phoenix 2 - 3 Melbourne Victory (2025-04-12)',
    2013725: 'Western United 1 - 0 Sydney FC (2025-04-27)',
    2015213: 'Western United 4 - 2 Auckland FC (2025-05-03)',
    2017461: 'Melbourne Victory 0 - 1 Auckland FC (2025-05-17)',
}

AUCKLAND_MATCHES = [
    (1886347, 4177),
    (1899585, 4177),
    (2015213, 4177),
    (2017461, 4177),
]

DATA_ROOT = Path.cwd() / 'skillcorner_data'
EXPORT_ROOT = Path.cwd() / 'sequence_response_exports_v6_audited'

CONFIG = dict(
    version='v7-sequence-review',
    pinned_commit='4340d274572876239c154c90bc507a9b3250a656',
    fps=10.0,
    ball_exit_tolerance_m=0.0,
    before_seconds=2.0,
    after_seconds=2.0,
    max_flight_seconds=8.0,
    central_fraction=0.40,
    # Frozen audited baseline reception criteria:
    reception_radius_m=2.8,
    reception_window_seconds=0.5,
    ground_ball_min_z_m=0.0,
    ground_ball_max_z_m=0.60,
    require_detected_reception=True,
    # Sensitivity-only expanded height variant:
    sensitivity_expanded_min_z_m=-0.25,
    sensitivity_expanded_max_z_m=1.20,
    # Response & context settings:
    previous_actions=3,
    context_seconds=10.0,
    velocity_seconds=0.5,
    pressure_distance_m=3.0,
    closing_speed_mps=0.5,
    escape_clearance_m=3.0,
    min_response_seconds=0.2,
    fixed_horizons_seconds=(0.5, 1.0, 2.0),
    # Trajectory-change review settings:
    touch_window_seconds=0.7,
    touch_velocity_frames=3,
    touch_min_speed_mps=2.0,
    touch_min_turn_deg=35.0,
    touch_min_delta_v_mps=4.0,
    touch_radius_m=2.8,
    touch_competitor_margin_m=1.0,
    touch_max_height_m=3.0,
    unit_grouping='Assumed 4-4-2: wide attackers assigned to midfield',
)


def download_match(match_id, data_root=DATA_ROOT, commit=CONFIG['pinned_commit']):
    match_id = str(match_id)
    destination = Path(data_root) / match_id
    destination.mkdir(parents=True, exist_ok=True)
    filenames = [
        f'{match_id}_match.json',
        f'{match_id}_tracking_extrapolated.jsonl',
        f'{match_id}_phases_of_play.csv',
        f'{match_id}_dynamic_events.csv',
    ]
    raw_root = f'https://raw.githubusercontent.com/SkillCorner/opendata/{commit}/data/matches/{match_id}'
    media_root = f'https://media.githubusercontent.com/media/SkillCorner/opendata/{commit}/data/matches/{match_id}'

    for filename in filenames:
        target = destination / filename
        partial = target.with_suffix(target.suffix + '.part')
        if target.exists() and target.stat().st_size > 0:
            continue
        base = media_root if filename.endswith('.jsonl') else raw_root
        request = Request(f'{base}/{filename}', headers={'User-Agent': 'Mozilla/5.0'})
        print(f'  Downloading {filename} ...', end=' ', flush=True)
        for attempt in range(3):
            try:
                with urlopen(request, timeout=180) as response, partial.open('wb') as output:
                    expected = response.headers.get('Content-Length')
                    while True:
                        chunk = response.read(1024 * 1024)
                        if not chunk:
                            break
                        output.write(chunk)
                size = partial.stat().st_size
                if size == 0 or (expected is not None and size != int(expected)):
                    raise OSError('Empty or incomplete download')
                with partial.open('rb') as check:
                    if check.read(128).startswith(b'version https://git-lfs.github.com/spec'):
                        raise OSError('Received Git LFS pointer instead of match data')
                partial.replace(target)
                print(f'done ({size / 1e6:.1f} MB)')
                break
            except (OSError, ValueError) as error:
                partial.unlink(missing_ok=True)
                if attempt == 2:
                    raise OSError(
                        f'Could not download {filename} after 3 attempts. '
                        f'Check internet access to raw.githubusercontent.com and media.githubusercontent.com, '
                        f'or place the original file in {destination} and rerun. Details: {error}'
                    ) from error
                time.sleep(attempt + 1)
    return destination


def load_match_raw(match_id, team_id=None, data_root=DATA_ROOT, commit=CONFIG['pinned_commit']):
    match_dir = download_match(match_id, data_root=data_root, commit=commit)
    with (match_dir / f'{match_id}_match.json').open(encoding='utf-8') as f:
        metadata = json.load(f)

    pitch_length = float(metadata.get('pitch_length') or 105.0)
    pitch_width = float(metadata.get('pitch_width') or 68.0)
    home_id = int(metadata['home_team']['id'])
    away_id = int(metadata['away_team']['id'])
    team_id = home_id if team_id is None else int(team_id)
    if team_id not in {home_id, away_id}:
        raise ValueError(f'Match {match_id}: team_id {team_id} not in {{{home_id}, {away_id}}}.')
    opponent_id = away_id if team_id == home_id else home_id
    team_names = {home_id: metadata['home_team']['name'], away_id: metadata['away_team']['name']}

    player_meta = {int(p['id']): p for p in metadata.get('players', [])}
    player_lookup = {
        int(p['id']): {
            'team_id': p.get('team_id'),
            'player_name': p.get('short_name') or ' '.join(filter(None, [p.get('first_name'), p.get('last_name')])),
        }
        for p in metadata.get('players', [])
    }

    records, frame_records = [], []
    with (match_dir / f'{match_id}_tracking_extrapolated.jsonl').open(encoding='utf-8') as f:
        for line in f:
            if not line.strip():
                continue
            row = json.loads(line)
            frame = int(row['frame'])
            possession = row.get('possession') or {}
            frame_records.append({
                'frame': frame, 'timestamp': row.get('timestamp'), 'period': row.get('period'),
                'possession_group': possession.get('group'), 'possession_player_id': possession.get('player_id'),
            })
            for player in row.get('player_data') or []:
                if player.get('x') is None or player.get('y') is None:
                    continue
                pid = player.get('player_id')
                info = player_lookup.get(pid, {})
                records.append({
                    'frame': frame, 'period': row.get('period'), 'timestamp': row.get('timestamp'),
                    'player_id': pid, 'player_name': info.get('player_name'), 'team_id': info.get('team_id'),
                    'is_ball': False, 'is_detected': bool(player.get('is_detected', True)),
                    'x': float(player['x']), 'y': float(player['y']), 'z': np.nan,
                })
            ball = row.get('ball_data') or {}
            if ball.get('x') is not None and ball.get('y') is not None:
                records.append({
                    'frame': frame, 'period': row.get('period'), 'timestamp': row.get('timestamp'),
                    'player_id': np.nan, 'player_name': 'Ball', 'team_id': np.nan,
                    'is_ball': True, 'is_detected': bool(ball.get('is_detected', True)),
                    'x': float(ball['x']), 'y': float(ball['y']), 'z': float(ball.get('z', np.nan)),
                })

    tracking = pd.DataFrame.from_records(records)
    frame_info = pd.DataFrame.from_records(frame_records).drop_duplicates('frame')
    phases = pd.read_csv(match_dir / f'{match_id}_phases_of_play.csv').sort_values(['period', 'frame_start']).reset_index(drop=True)
    events = pd.read_csv(match_dir / f'{match_id}_dynamic_events.csv', low_memory=False)
    del records, frame_records

    return dict(
        match_id=int(match_id), team_id=team_id, opponent_id=opponent_id,
        home_id=home_id, away_id=away_id, team_names=team_names,
        pitch_length=pitch_length, pitch_width=pitch_width,
        metadata=metadata, player_meta=player_meta, player_lookup=player_lookup,
        tracking=tracking, frame_info=frame_info, phases=phases, events=events,
    )


def assign_pass_opening_stage(r):
    """Stage 1: Where the pass went (orthogonal to defensive response and next action)."""
    if not r['reception_supported']:
        return 'Unverified reception'
    if r['controlled_central_progression']:
        return 'Central progression candidate'
    if r['arrival_zone'] == 'Selected team recovery':
        return 'Direct selected-team recovery'
    if r['direction'] == 'Backward':
        return 'Backward continuation'
    if r['arrival_zone'] == 'Wide':
        return 'Wide forward/lateral'
    if r['arrival_zone'] in ['Other central', 'Central pocket', 'Behind defence (central)']:
        return 'Other central forward/lateral'
    return 'Unknown / other zone'


def assign_defensive_response_stage(r):
    """Independent response flags; no claim that an approach caused the next action."""
    if not r['reception_supported']:
        return 'Unverified reception'
    if r['arrival_zone'] == 'Selected team recovery':
        return 'Direct recovery (no opponent response)'
    if not r['response_eligible']:
        return 'Response measurements unavailable'
    labels=[]
    for key,label in [('immediate_pressure_candidate','Approach-pressure candidate'),('pressure_then_loss_candidate','Approach preceded loss'),('separation_gain_candidate','Separation increased')]:
        if pd.notna(r.get(key)) and bool(r[key]):labels.append(label)
    return '; '.join(labels) if labels else 'No selected response flag'


def assign_release_pitch_third(start_x, pitch_length=105.0):
    """Pitch region at pass release (defending team's own goal is at -pitch_length/2)."""
    if pd.isna(start_x):
        return 'Unknown'
    cut = pitch_length / 6.0  # +/- 17.5m on a 105m pitch
    if start_x < -cut:
        return 'Defending third (own box side)'
    if start_x <= cut:
        return 'Middle third'
    return 'Opponent build-up third'


def longest_run(frames):
    a = np.sort(np.unique(np.asarray(frames, dtype=int)))
    if not len(a):
        return 0
    return int(max(map(len, np.split(a, np.where(np.diff(a) != 1)[0] + 1))))


def contact_support(samples, arrival, radius=2.8, window=0.5, min_z=0.0, max_z=0.6, consecutive=1, fps=10.0):
    if samples.empty or pd.isna(arrival):
        return False
    q = samples[(samples.frame - arrival).abs() <= round(window * fps)]
    q = q[q.detected_both.fillna(False) & ~q.carrier_conflict.fillna(True) & q.distance_m.le(radius) & q.ball_z.between(min_z, max_z)]
    return longest_run(q.frame) >= consecutive


def run_match_audit(source, destination, fps=10.0, opponent_id=1805, match_id=1886347, cfg=CONFIG, target_sample_size=36):
    """Tracking-only evidence audit with 36-scenario baseline grid + expanded-height sensitivity variant.
    Enforces strict full-context non-overlap for every selected review clip."""
    source, destination = Path(source), Path(destination)
    destination.mkdir(parents=True, exist_ok=True)
    names = [
        'opponent_pass_attempts', 'reception_responses', 'reception_diagnostics',
        'sequence_context', 'sequence_actions', 'context_events',
        'touch_diagnostics', 'touch_candidates', 'defender_distances',
    ]
    t = {n: pd.read_csv(source / f'{n}.csv') for n in names}
    p = t['opponent_pass_attempts'].set_index('pass_id', drop=False)
    r = t['reception_responses'].set_index('pass_id')
    d = t['reception_diagnostics']
    c = t['sequence_context'].set_index('pass_id')

    checks = []
    def check(name, cond):
        checks.append({'match_id': int(match_id), 'check': name, 'passed': bool(cond)})

    check('Unique pass IDs', p.index.is_unique and p.match_pass_id.is_unique)
    check('One response and context per pass', r.index.is_unique and c.index.is_unique and set(p.index) == set(r.index) == set(c.index))
    for name in ['reception_diagnostics', 'touch_diagnostics', 'touch_candidates', 'defender_distances']:
        if len(t[name]):
            check(name + ' foreign keys', set(t[name].pass_id) <= set(p.index))
    check('Unsupported receptions excluded from progression', not p.loc[~p.reception_supported, 'controlled_central_progression'].any())
    check('Unsupported receptions excluded from response', not p.loc[~p.reception_supported, 'response_eligible'].any())
    check('Missing responses remain missing', r.loc[~r.response_eligible, 'space_fraction_change'].isna().all())
    z = r.dropna(subset=['fixed_defender_distance_change_m', 'receiver_contribution_m', 'defender_contribution_m'])
    check('Fixed defender decomposition adds up', np.allclose(z.fixed_defender_distance_change_m, z.receiver_contribution_m + z.defender_contribution_m))
    check('Context contains target release', ((c.loc[p.index].context_start <= p.release_frame) & (c.loc[p.index].context_end >= p.release_frame)).all())

    groups = {pid: g for pid, g in d.groupby('pass_id')}
    empty = d.iloc[:0]
    scenarios, flags, base = [], {}, None

    # 36-scenario audited baseline sensitivity grid (0.0 to height)
    for radius in [2.0, 2.8, 3.5]:
        for window in [0.2, 0.3, 0.5]:
            for height in [0.3, 0.6]:
                for consecutive in [1, 2]:
                    key = f'r{radius}_w{window}_z0-{height}_n{consecutive}'
                    support = pd.Series({pid: contact_support(groups.get(pid, empty), row.arrival_frame, radius, window, 0.0, height, consecutive, fps) for pid, row in p.iterrows()})
                    flags[key] = support
                    cand = support & p.provider_outcome.eq('successful') & p.actual_next_team_id.eq(opponent_id) & ~p.outcome_conflict & p.forward_gain_m.gt(2) & p.provider_linked_arrival_zone.isin(['Central pocket', 'Behind defence (central)'])
                    scenarios.append(dict(
                        match_id=int(match_id), scenario=key, variant_type='baseline_grid',
                        radius_m=radius, window_seconds=window, min_z_m=0.0, max_z_m=height, consecutive_samples=consecutive,
                        supported_links=int(support.sum()), central_progression_candidates=int(cand.sum()),
                        changed_support_vs_baseline=int((support != p.reception_supported).sum()),
                    ))
                    if radius == 2.8 and window == 0.5 and height == 0.6 and consecutive == 1:
                        base = support

    # Explicit sensitivity variant: expanded height (-0.25 to 1.20 m)
    exp_min_z, exp_max_z = cfg['sensitivity_expanded_min_z_m'], cfg['sensitivity_expanded_max_z_m']
    for max_z_v, v_label in [(0.6, 'neg_z_tolerance_only'), (exp_max_z, 'expanded_low_control_variant')]:
        support_v = pd.Series({pid: contact_support(groups.get(pid, empty), row.arrival_frame, 2.8, 0.5, exp_min_z, max_z_v, 1, fps) for pid, row in p.iterrows()})
        cand_v = support_v & p.provider_outcome.eq('successful') & p.actual_next_team_id.eq(opponent_id) & ~p.outcome_conflict & p.forward_gain_m.gt(2) & p.provider_linked_arrival_zone.isin(['Central pocket', 'Behind defence (central)'])
        scenarios.append(dict(
            match_id=int(match_id), scenario=f'r2.8_w0.5_z{exp_min_z}-{max_z_v}_n1', variant_type=v_label,
            radius_m=2.8, window_seconds=0.5, min_z_m=exp_min_z, max_z_m=max_z_v, consecutive_samples=1,
            supported_links=int(support_v.sum()), central_progression_candidates=int(cand_v.sum()),
            changed_support_vs_baseline=int((support_v != p.reception_supported).sum()),
        ))

    check('Exported baseline contact rule reproduced', base.equals(p.reception_supported.reindex(base.index)))
    grid = pd.DataFrame(flags).reindex(p.index)
    sens = pd.DataFrame(scenarios)

    a = p[['match_id', 'match_pass_id', 'pass_id', 'period', 'release_frame', 'arrival_frame', 'provider_outcome',
           'reception_status', 'reception_supported', 'response_eligible', 'arrival_zone', 'next_action',
           'pass_opening_stage', 'controlled_central_progression', 'review_required']].copy()
    a['defensive_response_stage'] = r.reindex(a.index)['defensive_response_stage']
    a['support_scenarios'] = grid.sum(axis=1)
    a['total_scenarios'] = len(grid.columns)
    a['sensitivity_label'] = np.select(
        [a.support_scenarios.eq(len(grid.columns)), a.support_scenarios.eq(0)],
        ['Supported throughout tested grid', 'Unsupported throughout tested grid'],
        default='Threshold-sensitive support'
    )
    a['source_conflict'] = p.outcome_conflict | p.reception_status.str.contains('conflict', case=False, na=False)
    a['evidence_tier'] = np.select(
        [a.source_conflict, ~p.reception_supported, a.support_scenarios.eq(len(grid.columns))],
        ['Conflicting evidence', 'Insufficient reception support', 'Consistent and grid-stable'],
        default='Consistent but threshold-sensitive'
    )
    a['evidence_offset_seconds'] = (p.reception_evidence_frame - p.arrival_frame) / fps
    a['response_duration_seconds'] = (r.response_end - r.arrival_frame) / fps
    a['receiver_detected_at_arrival'] = r.receiver_detected_at_arrival
    a['extrapolated_defenders_at_arrival'] = r.defenders_extrapolated_at_arrival
    a['central_progression_candidate'] = p.controlled_central_progression
    a['coach_question'] = np.select(
        [a.source_conflict, ~p.reception_supported, p.controlled_central_progression,
         r.pressure_then_loss_candidate.eq(True), r.separation_gain_candidate.eq(True)],
        ['Which source disagrees, and does the tactical conclusion depend on this link?',
         'Does the defensive pattern remain interpretable without assigning a touch or reception?',
         'What changed before the central reception, and how did cover respond?',
         'Did the defender approach before loss, and did other forward options remain open?',
         'Did receiver movement, defender movement or a nearest-defender switch increase separation?'],
        default='How did shape and available options change, including cases without an automatic flag?'
    )
    a['automated_interpretation'] = a.evidence_tier + '. ' + a.sensitivity_label + '. Provider outcome: ' + a.provider_outcome.astype(str) + '. No independent touch confirmation.'

    # Stratified purposeful review with STRICT full-context [context_start, context_end] non-overlap for EVERY case
    buckets = {
        'central progression': a.central_progression_candidate,
        'aerial review': p.reception_status.str.contains('aerial', case=False, na=False),
        'conflict or disputed': a.source_conflict | p.reception_status.str.contains('Disputed', na=False),
        'pressure then loss': r.pressure_then_loss_candidate.eq(True),
        'threshold-sensitive': a.sensitivity_label.eq('Threshold-sensitive support') & p.reception_supported,
        'unflagged comparison': ~p.review_required & ~p.controlled_central_progression & ~r.pressure_then_loss_candidate.eq(True) & ~r.separation_gain_candidate.eq(True),
    }
    rng = np.random.default_rng(42)
    queues = {k: list(rng.permutation(a.index[v])) for k, v in buckets.items()}
    selected, intervals, reasons = [], [], {}

    def try_add(pid, label):
        if pid in selected or pid not in p.index:
            return False
        row = p.loc[pid]
        lo, hi = int(c.loc[pid, 'context_start']), int(c.loc[pid, 'context_end'])
        if any(per == row.period and lo <= end and hi >= start for per, start, end in intervals):
            return False
        selected.append(pid)
        intervals.append((row.period, lo, hi))
        reasons[pid] = label
        return True

    # Case studies are displayed separately; sampling has no forced examples.
    while len(selected) < target_sample_size and any(queues.values()):
        for label, queue in queues.items():
            while queue:
                pid = queue.pop()
                if try_add(pid, label):
                    break
            if len(selected) >= target_sample_size:
                break

    sample = a.loc[selected].copy().sort_values(['period', 'release_frame'])
    sample['selection_reason'] = sample.pass_id.map(reasons)
    for col in ['reviewer', 'reception_assessment', 'unit_grouping_assessment', 'pattern_assessment', 'alternative_explanation', 'review_notes']:
        sample[col] = ''
    sample['review_status'] = 'Not independently reviewed'

    check('Review sample full-context intervals do not overlap',
          all(not (p1 == p2 and s1 <= e2 and e1 >= s2) for i, (p1, s1, e1) in enumerate(intervals) for p2, s2, e2 in intervals[i + 1:]))
    check('Two separated samples do not satisfy persistence', longest_run([10, 12]) == 1 and longest_run([10, 11]) == 2)

    touch = t['touch_diagnostics']
    if len(touch):
        touch = touch.merge(p[['pass_id', 'period']].reset_index(drop=True), on='pass_id', validate='many_to_one').sort_values(['period', 'frame'])
        cluster, anchor, per, ids = 0, None, None, []
        for x in touch.itertuples():
            if per != x.period or anchor is None or x.frame - anchor > 6:
                cluster += 1
                anchor = x.frame
                per = x.period
            ids.append(cluster)
        touch['trajectory_candidate_cluster'] = ids

    coverage = p.groupby(['provider_outcome', 'direction'], dropna=False).agg(
        attempts=('pass_id', 'size'), supported_links=('reception_supported', 'sum'), response_eligible=('response_eligible', 'sum')
    ).reset_index()
    coverage['response_coverage_fraction'] = coverage.response_eligible / coverage.attempts

    for name, table in [
        ('audit_checks', pd.DataFrame(checks)), ('reception_sensitivity', sens),
        ('pass_evidence', a), ('review_sample', sample),
        ('coverage_by_outcome_direction', coverage), ('trajectory_candidate_clusters', touch),
    ]:
        table.to_csv(destination / f'{name}.csv', index=False)

    manifest = {n: {'sha256': hashlib.sha256((source / f'{n}.csv').read_bytes()).hexdigest(), 'rows': len(v)} for n, v in t.items()}
    base_grid_sens = sens[sens.variant_type == 'baseline_grid']
    exp_row = sens[sens.variant_type == 'expanded_low_control_variant'].iloc[0]
    summary = dict(
        match_id=int(match_id), attempts=len(p), supported_links=int(p.reception_supported.sum()),
        expanded_height_supported_links=int(exp_row.supported_links),
        response_eligible=int(p.response_eligible.sum()),
        central_progression_candidates=int(p.controlled_central_progression.sum()),
        checks_passed=sum(x['passed'] for x in checks), checks_total=len(checks),
        review_sample_size=len(sample), sensitivity_scenarios=len(base_grid_sens),
        baseline_support_range=[int(base_grid_sens.supported_links.min()), int(base_grid_sens.supported_links.max())],
        baseline_progression_range=[int(base_grid_sens.central_progression_candidates.min()), int(base_grid_sens.central_progression_candidates.max())],
        evidence_tiers=a.evidence_tier.value_counts().to_dict(),
        review_categories=sample.selection_reason.value_counts().to_dict(),
        source_manifest=manifest,
    )
    (destination / 'audit_summary.json').write_text(json.dumps(summary, indent=2))
    assert all(x['passed'] for x in checks), pd.DataFrame(checks).query('not passed').to_dict('records')
    return summary, a, sample, sens


def run_match_pipeline(match_id, team_id=None, unit_overrides=None, cfg=CONFIG, export_root=EXPORT_ROOT, keep_tracking=False, data_root=DATA_ROOT):
    """Run the frozen audited baseline pipeline + fixed-horizon responses + audit on a single match."""
    raw = load_match_raw(match_id, team_id=team_id, data_root=data_root, commit=cfg['pinned_commit'])
    MATCH_ID, TEAM_ID, OPPONENT_ID = raw['match_id'], raw['team_id'], raw['opponent_id']
    home_id, away_id, team_names = raw['home_id'], raw['away_id'], raw['team_names']
    PITCH_LENGTH, PITCH_WIDTH = raw['pitch_length'], raw['pitch_width']
    metadata, player_meta, player_lookup = raw['metadata'], raw['player_meta'], raw['player_lookup']
    tracking, frame_info, phases, events = raw['tracking'], raw['frame_info'], raw['phases'], raw['events']
    FPS = cfg['fps']

    # --- 1. State table & defensive episodes ---
    state_table = frame_info.sort_values(['period', 'frame']).copy().reset_index(drop=True)
    ball_rows = tracking[tracking.is_ball][['frame', 'x', 'y', 'is_detected']].rename(
        columns={'x': 'ball_x', 'y': 'ball_y', 'is_detected': 'ball_detected'})
    state_table = state_table.merge(ball_rows, on='frame', how='left', validate='one_to_one')
    state_table['ball_known'] = state_table[['ball_x', 'ball_y']].notna().all(axis=1)
    state_table['outside'] = state_table.ball_known & (
        (state_table.ball_x.abs() > PITCH_LENGTH / 2 + cfg['ball_exit_tolerance_m'])
        | (state_table.ball_y.abs() > PITCH_WIDTH / 2 + cfg['ball_exit_tolerance_m']))
    state_table['inside'] = state_table.ball_known & ~state_table.outside
    state_table['phase_team'] = np.nan
    state_table['event_team'] = np.nan
    for p in phases.itertuples():
        mask = (state_table.period == p.period) & state_table.frame.between(p.frame_start, p.frame_end)
        state_table.loc[mask, 'phase_team'] = p.team_in_possession_id
    if {'event_type', 'frame_start', 'frame_end', 'team_id', 'period'}.issubset(events.columns):
        for p in events[events.event_type == 'player_possession'].itertuples():
            mask = (state_table.period == p.period) & state_table.frame.between(p.frame_start, p.frame_end)
            state_table.loc[mask, 'event_team'] = p.team_id
    id_to_team = {int(p['id']): int(p['team_id']) for p in metadata['players']}
    state_table['carrier_team'] = state_table.possession_player_id.map(id_to_team)
    state_table['supported_team'] = state_table.phase_team.where(
        (state_table.phase_team == state_table.event_team) | (state_table.phase_team == state_table.carrier_team))
    state_table['phase_covered'] = state_table.phase_team.isin([home_id, away_id])

    ep_rows = []
    for period, chunk in state_table.groupby('period', sort=True):
        active, previous_team, restart_required, restart_reason, previous_frame = None, None, True, 'period_entry', None
        for r in chunk.itertuples():
            frame = int(r.frame)
            frame_gap = previous_frame is not None and frame != previous_frame + 1
            invalid = r.outside or not r.ball_known or not r.phase_covered or frame_gap
            if invalid:
                reason = ('ball_out' if r.outside else 'ball_missing' if not r.ball_known
                          else 'phase_gap' if not r.phase_covered else 'tracking_gap')
                if active is not None:
                    active.update(end_frame=frame, end_reason=reason, exit_extrapolated=bool(r.outside and not r.ball_detected))
                    ep_rows.append(active)
                    active = None
                restart_required, restart_reason, previous_team, previous_frame = True, reason, None, frame
                continue
            owner = r.phase_team
            supported = r.supported_team == owner
            if active is not None and owner == TEAM_ID:
                active.update(end_frame=frame, end_reason='selected_team_possession', exit_extrapolated=False)
                ep_rows.append(active)
                active = None
            if restart_required:
                if not supported:
                    previous_frame = frame
                    continue
                restart_required = False
                if owner == OPPONENT_ID:
                    active = dict(period=int(period), start_frame=frame,
                                  start_reason='opponent_restart_after_' + restart_reason, opponent_id=OPPONENT_ID)
            elif owner == OPPONENT_ID and previous_team == TEAM_ID and active is None:
                active = dict(period=int(period), start_frame=frame, start_reason='possession_loss', opponent_id=OPPONENT_ID)
            previous_team, previous_frame = owner, frame
        if active is not None:
            active.update(end_frame=int(chunk.frame.max()), end_reason='period_end', exit_extrapolated=False)
            ep_rows.append(active)
    possession_sequences = pd.DataFrame(ep_rows)
    possession_sequences = possession_sequences[possession_sequences.end_frame > possession_sequences.start_frame].reset_index(drop=True)
    possession_sequences.insert(0, 'sequence_id', np.arange(len(possession_sequences)))
    possession_sequences['duration_seconds'] = (possession_sequences.end_frame - possession_sequences.start_frame) / FPS
    state_by_frame = state_table.set_index('frame')

    # --- 2. Unit assignments & geometry helpers ---
    def initial_unit(pid):
        role = player_meta.get(int(pid), {}).get('player_role') or {}
        if role.get('acronym') == 'GK':
            return 'Goalkeeper'
        return {'Central Defender': 'Defence', 'Full Back': 'Defence',
                'Midfield': 'Midfield', 'Wide Attacker': 'Midfield',
                'Center Forward': 'Attack'}.get(role.get('position_group'), 'Unassigned')

    def player_label(pid):
        p = player_meta.get(int(pid), {})
        return str(p.get('number') if p.get('number') is not None else int(pid))

    assignments = {p: initial_unit(p) for p in player_meta}
    if unit_overrides:
        assignments.update(unit_overrides)

    @lru_cache(maxsize=None)
    def direction_for_period(period):
        rows = phases[phases['period'] == period]
        votes = []
        for row in rows.itertuples():
            side = getattr(row, 'attacking_side', None)
            if side not in {'left_to_right', 'right_to_left'}:
                continue
            sign = 1 if side == 'left_to_right' else -1
            if row.team_in_possession_id != TEAM_ID:
                sign *= -1
            votes.append(sign)
        return votes[0] if votes and len(set(votes)) == 1 else None

    frame_groups = {int(f): g for f, g in tracking.groupby('frame', sort=False)}

    @lru_cache(maxsize=20000)
    def positions(frame, period):
        g = frame_groups.get(int(frame))
        sign = direction_for_period(int(period))
        if g is None or sign is None:
            return pd.DataFrame(columns=tracking.columns)
        g = g.copy()
        g[['x', 'y']] *= sign
        return g

    def local_boundary(y, u):
        if len(u) < 2:
            return np.nan
        z = u.groupby('y').x.median().sort_index()
        return float(np.interp(y, z.index, z.values)) if len(z) >= 2 and z.index.min() <= y <= z.index.max() else np.nan

    def location_zone(x, y, g):
        team = g[g.team_id == TEAM_ID].copy()
        team['unit'] = team.player_id.map(assignments)
        d = local_boundary(y, team[team.unit == 'Defence'])
        m = local_boundary(y, team[team.unit == 'Midfield'])
        if abs(y) > PITCH_WIDTH * cfg['central_fraction'] / 2:
            return 'Wide'
        if not np.isfinite(d):
            return 'Unknown local defence'
        if x < d - 1:
            return 'Behind defence (central)'
        if not np.isfinite(m) or m <= d:
            return 'Unknown local midfield'
        if d + 1 < x < m - 1:
            return 'Central pocket'
        return 'Other central'

    @lru_cache(maxsize=20000)
    def structure(frame, period):
        g = positions(frame, period)
        t = g[g.team_id == TEAM_ID].copy()
        t['unit'] = t.player_id.map(assignments)
        out = t[t.unit != 'Goalkeeper']
        d = t[t.unit == 'Defence']
        m = t[t.unit == 'Midfield']
        return dict(
            dm_gap_m=m.x.median() - d.x.median() if len(m) and len(d) else np.nan,
            width_m=out.y.max() - out.y.min() if len(out) else np.nan,
            depth_m=out.x.max() - out.x.min() if len(out) else np.nan,
            defence_depth_spread_m=d.x.max() - d.x.min() if len(d) else np.nan,
            defence_mid_x=d.x.median() if len(d) else np.nan,
            midfield_players=len(m),
            team_players=len(t),
            extrapolated_players=int((~t.is_detected).sum()),
        )

    def nearest(frame, period, pid):
        g = positions(frame, period)
        r = g[g.player_id == pid]
        d = g[g.team_id == TEAM_ID]
        if len(r) != 1 or not len(d):
            return np.nan
        return float(np.linalg.norm(d[['x', 'y']].to_numpy() - r[['x', 'y']].iloc[0].to_numpy(), axis=1).min())

    def boundary(frame, period, require_opponent=True):
        if frame not in state_by_frame.index:
            return 'Missing tracking frame'
        s = state_by_frame.loc[frame]
        if s.period != period:
            return 'Period boundary'
        if not s.ball_known:
            return 'Ball missing'
        if s.outside:
            return 'Ball out'
        if not s.phase_covered:
            return 'Phase/stoppage gap'
        if require_opponent and s.phase_team != OPPONENT_ID:
            return 'Selected team possession'
        return None

    # --- 3. Frozen Audited Baseline Reception Validation (0.0 - 0.6 m) ---
    def assess_contact(samples):
        if samples.empty:
            return 'Unknown: no usable tracking', None
        measured = samples.dropna(subset=['distance_m'])
        if measured.empty:
            return 'Unknown: no usable tracking', None
        quality = measured[measured.detected_both] if cfg['require_detected_reception'] else measured
        close = quality[quality.distance_m <= cfg['reception_radius_m']]
        supported = close[close.ball_z.between(cfg['ground_ball_min_z_m'], cfg['ground_ball_max_z_m']) & ~close.carrier_conflict]
        if len(supported):
            return 'Ground proximity supported', supported.sort_values(['distance_m', 'frame']).iloc[0]
        if len(close):
            if close.carrier_conflict.any():
                return 'Review: tracking carrier conflict', close.sort_values('distance_m').iloc[0]
            if close.ball_z.isna().any():
                return 'Unknown: ball height missing', close.sort_values('distance_m').iloc[0]
            return 'Review: aerial proximity only', close.sort_values('distance_m').iloc[0]
        if len(measured[measured.distance_m <= cfg['reception_radius_m']]):
            return 'Unknown: proximity only in extrapolated tracking', measured.sort_values('distance_m').iloc[0]
        if len(quality) == len(samples):
            return 'Disputed: outside reception radius', quality.sort_values('distance_m').iloc[0]
        return 'Unknown: incomplete tracking coverage', measured.sort_values('distance_m').iloc[0]

    def reception_check(release, arrival, period, receiver_id, receiver_end):
        span = int(round(cfg['reception_window_seconds'] * FPS))
        lo, hi = arrival, arrival
        if boundary(arrival, period, False):
            return dict(reception_status='Unknown: arrival boundary', reception_supported=False,
                        sensitivity_expanded_height_supported=False), []
        for f in range(arrival - 1, max(release + 1, arrival - span) - 1, -1):
            if boundary(f, period, False):
                break
            lo = f
        for f in range(arrival + 1, min(int(receiver_end), arrival + span) + 1):
            if boundary(f, period, False):
                break
            hi = f
        recs = []
        for f in range(lo, hi + 1):
            g = positions(f, period)
            b = g[g.is_ball]
            r = g[g.player_id == receiver_id]
            s = state_by_frame.loc[f] if f in state_by_frame.index else None
            carrier = s.possession_player_id if s is not None else np.nan
            dist, z, det = np.nan, np.nan, False
            if len(b) == 1 and len(r) == 1:
                dist = float(np.linalg.norm(b[['x', 'y']].iloc[0].to_numpy() - r[['x', 'y']].iloc[0].to_numpy()))
                z = b.iloc[0].z
                det = bool(b.iloc[0].is_detected and r.iloc[0].is_detected)
            recs.append(dict(
                frame=f, distance_m=dist, ball_z=z, detected_both=det,
                tracking_carrier_id=carrier,
                carrier_conflict=bool(pd.notna(carrier) and carrier != receiver_id),
            ))
        q = pd.DataFrame(recs)
        status, best = assess_contact(q)
        exact = q[q.frame == arrival].iloc[0]
        # Sensitivity-only check: expanded height (-0.25 to 1.20 m)
        exp_sup = contact_support(
            q, arrival, radius=cfg['reception_radius_m'], window=cfg['reception_window_seconds'],
            min_z=cfg['sensitivity_expanded_min_z_m'], max_z=cfg['sensitivity_expanded_max_z_m'],
            consecutive=1, fps=FPS
        )
        return dict(
            reception_status=status,
            reception_supported=(status == 'Ground proximity supported'),
            sensitivity_expanded_height_supported=bool(exp_sup),
            reception_check_start=lo, reception_check_end=hi,
            ball_receiver_distance_at_arrival_m=exact.distance_m,
            ball_height_at_arrival_m=exact.ball_z,
            ball_receiver_min_distance_m=q.distance_m.min(),
            reception_evidence_frame=best.frame if best is not None else np.nan,
            reception_evidence_height_m=best.ball_z if best is not None else np.nan,
            reception_detected_fraction=float(q.detected_both.mean()),
        ), recs

    # --- 4. Pass attempts & defensive structure ---
    reception_diagnostics = []
    poss = events[events.event_type.eq('player_possession')].sort_values(['period', 'frame_start', 'frame_end']).copy()
    attempts = poss[poss.team_id.eq(OPPONENT_ID) & poss.end_type.eq('pass')].copy()
    options = events[events.event_type.eq('passing_option')].copy()
    option_groups = {k: g for k, g in options.groupby('associated_player_possession_event_id')}
    rows, option_rows = [], []

    for p in attempts.itertuples():
        release = int(p.frame_end)
        period = int(p.period)
        g = positions(release, period)
        ball = g[g.is_ball]
        origin = ball[['x', 'y']].iloc[0].to_numpy() if len(ball) else np.array([np.nan, np.nan])
        mpid = f'{MATCH_ID}_{p.event_id}'
        row = dict(
            match_id=MATCH_ID, defending_team_id=TEAM_ID, defending_team=team_names[TEAM_ID],
            opponent_team=team_names[OPPONENT_ID], match_pass_id=mpid, pass_id=p.event_id,
            period=period, release_frame=release, passer_id=int(p.player_id), passer_name=p.player_name,
            intended_receiver_id=p.player_targeted_id, provider_outcome=p.pass_outcome,
            provider_phase=p.phase_index, provider_interruption_after=p.game_interruption_after,
            start_x=origin[0], start_y=origin[1],
            release_pitch_third=assign_release_pitch_third(origin[0], PITCH_LENGTH),
            release_boundary=boundary(release, period),
            arrival_frame=np.nan, actual_next_player_id=np.nan, actual_next_team_id=np.nan,
            end_x=np.nan, end_y=np.nan, arrival_zone='Unknown',
            reception_status='Unknown: no linked possession', reception_supported=False,
            sensitivity_expanded_height_supported=False,
            next_action='Unknown', destination_status='No linked next possession',
        )
        following = poss[(poss.period == period) & (poss.frame_start > release)]
        nxt = following.iloc[0] if len(following) else None
        if nxt is not None and nxt.frame_start - release <= cfg['max_flight_seconds'] * FPS:
            arrival = int(nxt.frame_start)
            stop = next((boundary(f, period, False) for f in range(release, arrival + 1) if boundary(f, period, False)), None)
            interruption = pd.notna(p.game_interruption_after) and str(p.game_interruption_after).lower() not in ['none', 'nan', 'no_interruption', 'no interruption']
            if stop or interruption:
                row['destination_status'] = 'Unlinked: ' + (stop or 'Provider interruption')
            else:
                a = positions(arrival, period)
                r = a[a.player_id == nxt.player_id]
                row.update(
                    arrival_frame=arrival, actual_next_player_id=nxt.player_id,
                    actual_next_team_id=nxt.team_id, next_action=nxt.end_type,
                    destination_status='Next observed possession; not proven touch attribution',
                )
                if len(r):
                    x, y = r[['x', 'y']].iloc[0]
                    row.update(end_x=x, end_y=y)
                    row['arrival_zone'] = location_zone(x, y, a) if nxt.team_id == OPPONENT_ID else 'Selected team recovery'
        if pd.notna(row['arrival_frame']):
            check, diagnostics = reception_check(release, int(row['arrival_frame']), period, int(row['actual_next_player_id']), int(nxt.frame_end))
            row.update(check)
            reception_diagnostics.extend(dict(match_id=MATCH_ID, match_pass_id=mpid, pass_id=p.event_id, **d) for d in diagnostics)
        row['provider_linked_arrival_zone'] = row['arrival_zone']
        row['provider_linked_next_action'] = row['next_action']
        if not row['reception_supported']:
            row['arrival_zone'] = 'Unverified reception'
            row['next_action'] = 'Unverified linked action'

        # Preserve audited baseline outcome_conflict while exposing transparent sub-flags
        row['team_turnover_conflict'] = bool(
            p.pass_outcome == 'successful' and pd.notna(row['actual_next_team_id']) and row['actual_next_team_id'] != OPPONENT_ID
        )
        row['unintended_teammate_reception'] = bool(
            p.pass_outcome == 'successful' and row['actual_next_team_id'] == OPPONENT_ID
            and pd.notna(p.player_targeted_id) and row['actual_next_player_id'] != p.player_targeted_id
        )
        row['outcome_conflict'] = bool(row['team_turnover_conflict'] or row['unintended_teammate_reception'])

        team = g[g.team_id == TEAM_ID].copy()
        team['unit'] = team.player_id.map(assignments)
        for unit in ['Defence', 'Midfield']:
            u = team[team.unit == unit]
            a_b = local_boundary(row['start_y'], u)
            b_b = local_boundary(row['end_y'], u) if pd.notna(row['end_y']) else np.nan
            row['crosses_release_' + unit.lower() + '_reference'] = (
                bool(row['start_x'] > a_b + 1 and row['end_x'] < b_b - 1)
                if np.isfinite([a_b, b_b, row['start_x'], row['end_x']]).all() else None
            )
        row['forward_gain_m'] = row['start_x'] - row['end_x']
        row['direction'] = (
            'Unknown' if pd.isna(row['forward_gain_m'])
            else 'Forward' if row['forward_gain_m'] > 2
            else 'Backward' if row['forward_gain_m'] < -2 else 'Lateral'
        )
        row['controlled_central_progression'] = bool(
            row['reception_supported'] and p.pass_outcome == 'successful'
            and row['actual_next_team_id'] == OPPONENT_ID and not row['outcome_conflict']
            and row['forward_gain_m'] > 2 and row['arrival_zone'] in ['Central pocket', 'Behind defence (central)']
        )
        row['pass_opening_stage'] = assign_pass_opening_stage(row)

        lo = release
        if not boundary(release, period):
            for f in range(release - 1, release - int(cfg['before_seconds'] * FPS) - 1, -1):
                if boundary(f, period):
                    break
                lo = f
        anchor = int(row['arrival_frame']) if pd.notna(row['arrival_frame']) else release
        hi = release
        end_reason = boundary(release, period) or 'Configured horizon'
        for f in (range(release + 1, anchor + int(cfg['after_seconds'] * FPS) + 1) if not boundary(release, period) else []):
            reason = boundary(f, period)
            if reason:
                end_reason = reason
                break
            hi = f
            if pd.notna(row['arrival_frame']) and nxt is not None and f >= int(nxt.frame_end):
                end_reason = 'Next receiver action'
                break
        row.update(window_start=lo, window_end=hi, window_end_reason=end_reason)
        for tag, f in [('before', lo), ('release', release), ('arrival', anchor), ('after', hi)]:
            valid = not boundary(f, period) and (tag != 'arrival' or pd.notna(row['arrival_frame']))
            for key, v in (structure(f, period) if valid else {k: np.nan for k in structure(release, period)}).items():
                row[tag + '_' + key] = v
        row['carrier_distance_release_m'] = nearest(release, period, p.player_id)
        row['receiver_distance_arrival_m'] = nearest(anchor, period, row['actual_next_player_id']) if row['actual_next_team_id'] == OPPONENT_ID else np.nan
        row['receiver_distance_after_m'] = nearest(hi, period, row['actual_next_player_id']) if row['actual_next_team_id'] == OPPONENT_ID and hi >= anchor else np.nan
        row['after_seconds_observed'] = (hi - anchor) / FPS if hi >= anchor and pd.notna(row['arrival_frame']) else np.nan
        row['receiver_distance_change_m'] = row['receiver_distance_after_m'] - row['receiver_distance_arrival_m']
        row['dm_gap_change_m'] = row['after_dm_gap_m'] - row['release_dm_gap_m']
        row['width_change_m'] = row['after_width_m'] - row['release_width_m']
        row['defence_line_shift_m'] = row['after_defence_mid_x'] - row['release_defence_mid_x']
        row['review_required'] = bool(
            not row['reception_supported'] or row['outcome_conflict']
            or pd.isna(row['arrival_frame']) or row['release_boundary']
        )
        rows.append(row)

        for o in option_groups.get(p.event_id, pd.DataFrame()).itertuples():
            if o.frame_start <= release <= o.frame_end:
                cand = g[g.player_id == o.player_id]
                zone = location_zone(cand.iloc[0].x, cand.iloc[0].y, g) if len(cand) else 'Unknown'
                option_rows.append(dict(
                    match_id=MATCH_ID, match_pass_id=mpid, pass_id=p.event_id,
                    receiver_id=o.player_id, provider_targeted=o.targeted, zone_at_release=zone,
                    nearest_defender_m=nearest(release, period, o.player_id),
                    provider_xpass=getattr(o, 'xpass_completion', np.nan),
                    provider_xthreat=getattr(o, 'xthreat', np.nan),
                ))

    passes = pd.DataFrame(rows)
    reception_diagnostics = pd.DataFrame(reception_diagnostics)
    passes['outcome_display'] = np.where(
        passes.reception_supported,
        passes.provider_outcome.astype(str) + ' (proximity supported)',
        passes.provider_outcome.astype(str) + ' (provider label; reception unverified)'
    )
    release_options = pd.DataFrame(option_rows)

    chain, previous, chains = 0, None, []
    for p in passes.itertuples():
        connected = (
            previous is not None and previous.reception_supported and not previous.outcome_conflict
            and p.period == previous.period and pd.notna(p.provider_phase) and p.provider_phase == previous.provider_phase
            and not any(boundary(f, p.period) for f in range(previous.release_frame, p.release_frame + 1))
        )
        if not connected:
            chain += 1
        chains.append(chain)
        previous = p
    passes['chain_id'] = chains
    passes['match_chain_id'] = [f'{MATCH_ID}_{c}' for c in chains]

    # --- 5. Sequence context, variable-window responses & fixed-horizon responses ---
    pass_lookup = passes.set_index('pass_id', drop=False)
    next_ids = {}
    for p in passes.itertuples():
        if pd.isna(p.arrival_frame) or not p.reception_supported:
            continue
        q = poss[(poss.period == p.period) & (poss.frame_start == p.arrival_frame) & (poss.player_id == p.actual_next_player_id)]
        if len(q) == 1:
            next_ids[p.pass_id] = q.iloc[0].event_id
    predecessors = {}
    for src, dst in next_ids.items():
        p = pass_lookup.loc[src]
        if p.provider_outcome == 'successful' and not p.outcome_conflict and dst in pass_lookup.index:
            nxt = pass_lookup.loc[dst]
            if p.actual_next_player_id == nxt.passer_id and not any(boundary(f, int(p.period)) for f in range(int(p.release_frame), int(nxt.release_frame) + 1)):
                predecessors.setdefault(dst, []).append(src)

    def previous_chain(pid):
        ch, seen, cur = [], {pid}, pid
        for _ in range(cfg['previous_actions']):
            ids = predecessors.get(cur, [])
            if len(ids) != 1 or ids[0] in seen:
                break
            cur = ids[0]
            seen.add(cur)
            ch.append(cur)
        return ch[::-1]

    def player_xy(frame, period, pid):
        g = positions(int(frame), int(period))
        r = g[g.player_id == pid]
        return r[['x', 'y']].iloc[0].to_numpy(float) if len(r) == 1 else None

    def movement(frame, period, pid, lower):
        old = int(frame - round(cfg['velocity_seconds'] * FPS))
        if old < lower or any(boundary(f, period) for f in range(old, int(frame) + 1)):
            return None
        a, b = player_xy(old, period, pid), player_xy(frame, period, pid)
        return (b - a) / cfg['velocity_seconds'] if a is not None and b is not None else None

    def forward_space(frame, period, pid):
        r = player_xy(frame, period, pid)
        g = positions(int(frame), int(period))
        d = g[g.team_id == TEAM_ID]
        if r is None or len(d) < 7 or boundary(int(frame), int(period)):
            return np.nan, []
        pts = [r + np.array([-rad * np.cos(a), rad * np.sin(a)]) for rad in [3.0, 5.0] for a in np.deg2rad([-60, -30, 0, 30, 60])]
        pts = [x for x in pts if abs(x[0]) <= PITCH_LENGTH / 2 and abs(x[1]) <= PITCH_WIDTH / 2]
        if not pts:
            return np.nan, []
        dists = np.linalg.norm(np.array(pts)[:, None, :] - d[['x', 'y']].to_numpy()[None, :, :], axis=2).min(axis=1)
        return float(np.mean(dists >= cfg['escape_clearance_m'])), list(zip(pts, dists >= cfg['escape_clearance_m']))

    def nearest_identity(frame, period, pid):
        r = player_xy(frame, period, pid)
        g = positions(int(frame), int(period))
        d = g[g.team_id == TEAM_ID]
        if r is None or d.empty:
            return None
        return int(d.iloc[np.linalg.norm(d[['x', 'y']].to_numpy() - r, axis=1).argmin()].player_id)

    context_rows, action_rows, movement_events, response_rows, defender_rows, fixed_rows = [], [], [], [], [], []
    norm = lambda x1, x2: float(np.linalg.norm(x1 - x2))

    for p in passes.itertuples():
        period, release = int(p.period), int(p.release_frame)
        ch = previous_chain(p.pass_id)
        lo = release
        if not boundary(release, period):
            for f in range(release - 1, release - int(cfg['context_seconds'] * FPS) - 1, -1):
                if boundary(f, period):
                    break
                lo = f
        ch = [eid for eid in ch if int(pass_lookup.loc[eid].release_frame) >= lo]
        follow = next_ids.get(p.pass_id)
        follow = follow if follow in pass_lookup.index and pass_lookup.loc[follow].passer_id == p.actual_next_player_id and p.actual_next_team_id == OPPONENT_ID and not p.outcome_conflict else None
        hi = int(p.window_end)
        if follow is not None and not boundary(release, period):
            proposed = min(int(pass_lookup.loc[follow].window_end), release + int(15 * FPS))
            for f in range(hi + 1, proposed + 1):
                if boundary(f, period):
                    break
                hi = f
        context_rows.append(dict(
            match_id=MATCH_ID, match_pass_id=p.match_pass_id, pass_id=p.pass_id,
            context_start=lo, context_end=hi, previous_pass_ids=' | '.join(ch),
            n_previous_linked=len(ch), following_pass_id=follow,
            context_start_reason=boundary(lo - 1, period) or 'Configured lookback',
            target_response_end=int(p.window_end),
        ))
        for order, eid in enumerate(ch + [p.pass_id] + ([follow] if follow else [])):
            e = pass_lookup.loc[eid]
            action_rows.append(dict(
                match_id=MATCH_ID, target_pass_id=p.pass_id, event_id=eid,
                relation='target' if eid == p.pass_id else 'following' if eid == follow else 'previous',
                order=order, frame=int(e.release_frame), seconds_from_target=(e.release_frame - release) / FPS,
                player=e.passer_name, outcome=e.outcome_display, direction=e.direction, arrival_zone=e.arrival_zone,
            ))
        ev = events[(events.period == period) & events.event_type.isin(['off_ball_run', 'on_ball_engagement']) & (events.frame_start <= hi) & (events.frame_end >= lo)]
        for e in ev.itertuples():
            movement_events.append(dict(
                match_id=MATCH_ID, target_pass_id=p.pass_id, event_id=e.event_id,
                event_type=e.event_type, subtype=e.event_subtype, player_id=e.player_id, team_id=e.team_id,
                frame_start=max(lo, int(e.frame_start)), frame_end=min(hi, int(e.frame_end)),
                timing='began before target release' if e.frame_start <= release else 'began after target release',
            ))

        row = dict(
            match_id=MATCH_ID, match_pass_id=p.match_pass_id, pass_id=p.pass_id,
            response_eligible=False, response_status='No supported consistent opponent reception',
            receiver_id=p.actual_next_player_id, arrival_frame=p.arrival_frame,
            response_end=p.window_end, reception_status=p.reception_status,
            receiver_detected_at_arrival=None, defenders_extrapolated_at_arrival=np.nan,
            approach_vx=np.nan, approach_vy=np.nan, movement_toward_defending_goal_mps=np.nan,
            nearest_at_arrival=np.nan, nearest_at_end=np.nan, nearest_changed=None,
            fixed_defender_distance_change_m=np.nan, receiver_contribution_m=np.nan, defender_contribution_m=np.nan,
            space_fraction_arrival=np.nan, space_fraction_end=np.nan, space_fraction_change=np.nan,
            immediate_pressure_candidate=None, pressure_then_loss_candidate=None, separation_gain_candidate=None,
            forward_space_shrank=None, receiver_retreat_m=np.nan, crossed_behind_before_reception=None,
            relative_closing_speed_mps=np.nan,
        )
        valid = (
            p.reception_supported and not boundary(release, period) and pd.notna(p.arrival_frame)
            and p.actual_next_team_id == OPPONENT_ID and not p.outcome_conflict
            and not boundary(int(p.arrival_frame), period)
        )
        if valid:
            a, end, pid = int(p.arrival_frame), int(p.window_end), int(p.actual_next_player_id)
            ag = positions(a, period)
            ar = ag[ag.player_id == pid]
            row['receiver_detected_at_arrival'] = bool(ar.iloc[0].is_detected) if len(ar) == 1 else None
            row['defenders_extrapolated_at_arrival'] = int((~ag.loc[ag.team_id == TEAM_ID, 'is_detected']).sum())
            row['response_eligible'] = bool(end - a >= cfg['min_response_seconds'] * FPS)
            row['response_status'] = 'Observed response interval' if row['response_eligible'] else 'Too short / immediate next action'
            vel = movement(a, period, pid, lo)
            if vel is not None:
                row.update(approach_vx=vel[0], approach_vy=vel[1], movement_toward_defending_goal_mps=-vel[0])
            nid = nearest_identity(a, period, pid)
            row['nearest_at_arrival'] = nid
            space, _ = forward_space(a, period, pid)
            row['space_fraction_arrival'] = space
            r0 = player_xy(a, period, pid)
            d0 = player_xy(a, period, nid) if nid is not None else None
            dv = movement(a, period, nid, lo) if nid is not None else None
            if d0 is not None and vel is not None and dv is not None:
                diff = r0 - d0
                dist = np.linalg.norm(diff)
                closing = -float(np.dot(diff / dist, vel - dv)) if dist > 0 else np.nan
                row['relative_closing_speed_mps'] = closing
                row['immediate_pressure_candidate'] = bool(dist <= cfg['pressure_distance_m'] and closing >= cfg['closing_speed_mps']) if np.isfinite(closing) else None
            crossings = []
            for f in range(max(lo, a - 20), a + 1):
                r_pt = player_xy(f, period, pid)
                g_f = positions(f, period)
                t_f = g_f[g_f.team_id == TEAM_ID].copy()
                t_f['unit'] = t_f.player_id.map(assignments)
                bx = local_boundary(r_pt[1], t_f[t_f.unit == 'Defence']) if r_pt is not None else np.nan
                crossings.append((f, r_pt[0] - bx if r_pt is not None and np.isfinite(bx) and not boundary(f, period) else np.nan))
            seen_front, crossed, any_known = False, False, False
            for _, delta in crossings:
                if not np.isfinite(delta):
                    seen_front = False
                    continue
                any_known = True
                if delta > 1:
                    seen_front = True
                if seen_front and delta < -1:
                    crossed = True
            row['crossed_behind_before_reception'] = crossed if any_known else None
            if row['response_eligible']:
                r1 = player_xy(end, period, pid)
                d1 = player_xy(end, period, nid) if nid is not None else None
                row['nearest_at_end'] = nearest_identity(end, period, pid)
                row['nearest_changed'] = bool(row['nearest_at_end'] != nid) if nid is not None and row['nearest_at_end'] is not None else None
                sp, _ = forward_space(end, period, pid)
                row['space_fraction_end'] = sp
                row['space_fraction_change'] = sp - space
                row['forward_space_shrank'] = bool(sp < space) if np.isfinite([sp, space]).all() else None
                row['receiver_retreat_m'] = r1[0] - r0[0] if r1 is not None else np.nan
                if r1 is not None and d0 is not None and d1 is not None:
                    rc = 0.5 * ((norm(r1, d0) - norm(r0, d0)) + (norm(r1, d1) - norm(r0, d1)))
                    dc = 0.5 * ((norm(r0, d1) - norm(r0, d0)) + (norm(r1, d1) - norm(r1, d0)))
                    row.update(receiver_contribution_m=rc, defender_contribution_m=dc, fixed_defender_distance_change_m=norm(r1, d1) - norm(r0, d0))
                row['separation_gain_candidate'] = bool(p.receiver_distance_change_m >= 1) if pd.notna(p.receiver_distance_change_m) else None
                approach = bool(d0 is not None and d1 is not None and np.linalg.norm(d1 - r0) < np.linalg.norm(d0 - r0) - 0.5)
                row['pressure_then_loss_candidate'] = bool(p.next_action == 'possession_loss' and approach and nearest(end, period, pid) <= cfg['pressure_distance_m'])
            for f in range(max(lo, a - 10), min(hi, end) + 1, 2):
                r_pt = player_xy(f, period, pid)
                if r_pt is None or boundary(f, period):
                    continue
                for d_row in positions(f, period).query('team_id == @TEAM_ID').itertuples():
                    defender_rows.append(dict(
                        match_id=MATCH_ID, pass_id=p.pass_id, frame=f, seconds_from_arrival=(f - a) / FPS,
                        receiver_id=pid, defender_id=int(d_row.player_id),
                        distance_m=float(np.linalg.norm(r_pt - np.array([d_row.x, d_row.y]))),
                        defender_detected=d_row.is_detected,
                    ))

        # Assign orthogonal defensive_response_stage
        row['defensive_response_stage'] = assign_defensive_response_stage({
            'reception_supported': p.reception_supported,
            'arrival_zone': p.arrival_zone,
            'response_eligible': row['response_eligible'],
            'pressure_then_loss_candidate': row['pressure_then_loss_candidate'],
            'separation_gain_candidate': row['separation_gain_candidate'],
            'immediate_pressure_candidate': row['immediate_pressure_candidate'],
        })
        response_rows.append(row)

        # Fixed-horizon response metrics (0.5, 1.0, 2.0 s) to avoid unequal-duration comparisons
        for seconds in cfg['fixed_horizons_seconds']:
            fh = dict(
                match_id=MATCH_ID, match_pass_id=p.match_pass_id, pass_id=p.pass_id,
                pass_opening_stage=p.pass_opening_stage, defensive_response_stage=row['defensive_response_stage'],
                horizon_seconds=seconds, available=False, reason='No eligible response',
                nearest_distance_change_m=np.nan, fixed_defender_distance_change_m=np.nan,
                receiver_contribution_m=np.nan, defender_contribution_m=np.nan,
                static_forward_clearance_change=np.nan, all_defenders_and_receiver_detected=False,
            )
            if row['response_eligible']:
                a_f = int(p.arrival_frame)
                end_f = a_f + round(seconds * FPS)
                pid_f = int(p.actual_next_player_id)
                fh['reason'] = 'Next action or observation boundary before horizon'
                if end_f <= p.window_end:
                    fh['reason'] = 'Missing position or boundary'
                    if not any(boundary(f, period) for f in range(a_f, end_f + 1)):
                        v0, v1 = nearest(a_f, period, pid_f), nearest(end_f, period, pid_f)
                        s0, _ = forward_space(a_f, period, pid_f)
                        s1, _ = forward_space(end_f, period, pid_f)
                        if np.isfinite([v0, v1, s0, s1]).all():
                            fh.update(available=True, reason='Observed fixed horizon',
                                      nearest_distance_change_m=v1 - v0, static_forward_clearance_change=s1 - s0)
                            nid_f = row['nearest_at_arrival']
                            r0_f, r1_f = player_xy(a_f, period, pid_f), player_xy(end_f, period, pid_f)
                            d0_f = player_xy(a_f, period, nid_f) if pd.notna(nid_f) else None
                            d1_f = player_xy(end_f, period, nid_f) if pd.notna(nid_f) else None
                            if r0_f is not None and r1_f is not None and d0_f is not None and d1_f is not None:
                                rc_f = 0.5 * ((norm(r1_f, d0_f) - norm(r0_f, d0_f)) + (norm(r1_f, d1_f) - norm(r0_f, d1_f)))
                                dc_f = 0.5 * ((norm(r0_f, d1_f) - norm(r0_f, d0_f)) + (norm(r1_f, d1_f) - norm(r1_f, d0_f)))
                                fh.update(receiver_contribution_m=rc_f, defender_contribution_m=dc_f,
                                          fixed_defender_distance_change_m=norm(r1_f, d1_f) - norm(r0_f, d0_f))
                            qual = []
                            for f in range(a_f, end_f + 1):
                                gf = positions(f, period)
                                rr = gf[gf.player_id == pid_f]
                                dd = gf[gf.team_id == TEAM_ID]
                                qual.append(len(rr) == 1 and bool(rr.is_detected.all()) and len(dd) == 11 and bool(dd.is_detected.all()))
                            fh['all_defenders_and_receiver_detected'] = all(qual)
            fixed_rows.append(fh)

    sequence_context = pd.DataFrame(context_rows)
    sequence_actions = pd.DataFrame(action_rows)
    context_events = pd.DataFrame(movement_events)
    responses = pd.DataFrame(response_rows)
    defender_distances = pd.DataFrame(defender_rows)
    fixed_horizons = pd.DataFrame(fixed_rows)

    passes['response_eligible'] = passes.pass_id.map(responses.set_index('pass_id').response_eligible)
    passes['defensive_response_stage'] = passes.pass_id.map(responses.set_index('pass_id').defensive_response_stage)
    for col in ['receiver_distance_change_m', 'dm_gap_change_m', 'width_change_m', 'defence_line_shift_m']:
        passes.loc[~passes.response_eligible, col] = np.nan

    # --- 6. Trajectory-change diagnostics ---
    def velocity_change(xy, dt):
        k = (len(xy) - 1) // 2
        t = np.arange(k + 1) * dt
        inc = np.polyfit(t, xy[:k + 1], 1)[0]
        out = np.polyfit(t, xy[k:], 1)[0]
        a_n, b_n = np.linalg.norm(inc), np.linalg.norm(out)
        ang = np.degrees(np.arccos(np.clip(np.dot(inc, out) / (a_n * b_n), -1, 1))) if min(a_n, b_n) > 1e-8 else np.nan
        return a_n, b_n, float(ang), float(np.linalg.norm(out - inc))

    touch_rows, candidate_rows = [], []
    k = cfg['touch_velocity_frames']
    t_span = int(round(cfg['touch_window_seconds'] * FPS))
    for p in passes.itertuples():
        if pd.isna(p.arrival_frame):
            continue
        period, arrival, release = int(p.period), int(p.arrival_frame), int(p.release_frame)
        scored = []
        for f in range(max(release + k + 1, arrival - t_span), arrival + t_span + 1):
            win = list(range(f - k, f + k + 1))
            if any(boundary(j, period, False) for j in win):
                continue
            balls = []
            for j in win:
                b = positions(j, period)
                b = b[b.is_ball]
                if len(b) != 1 or not bool(b.iloc[0].is_detected):
                    break
                balls.append(b.iloc[0])
            if len(balls) != len(win):
                continue
            xy = np.array([[b.x, b.y] for b in balls])
            a_n, b_n, ang, dv = velocity_change(xy, 1 / FPS)
            if min(a_n, b_n) < cfg['touch_min_speed_mps'] or not np.isfinite(ang) or ang < cfg['touch_min_turn_deg'] or dv < cfg['touch_min_delta_v_mps']:
                continue
            scored.append(dict(frame=f, incoming_speed_mps=a_n, outgoing_speed_mps=b_n, turn_degrees=ang, velocity_change_mps=dv, ball_height_m=balls[k].z))
        peaks = []
        for q in sorted(scored, key=lambda x: x['turn_degrees'], reverse=True):
            if all(abs(q['frame'] - x['frame']) > 2 * k for x in peaks):
                peaks.append(q)
        for q in sorted(peaks, key=lambda x: x['frame']):
            f = q['frame']
            g = positions(f, period)
            ball = g[g.is_ball].iloc[0]
            players = g[~g.is_ball & g.team_id.notna()].copy()
            players['ball_distance_m'] = np.hypot(players.x - ball.x, players.y - ball.y)
            players = players.sort_values('ball_distance_m')
            near = players.head(3)
            plausible = players[players.ball_distance_m <= cfg['touch_radius_m']]
            first = near.iloc[0] if len(near) else None
            gap = near.iloc[1].ball_distance_m - first.ball_distance_m if len(near) > 1 else np.nan
            z = q['ball_height_m']
            height_ok = pd.notna(z) and 0.3 < z <= cfg['touch_max_height_m']
            ground = pd.notna(z) and 0.0 <= z <= 0.3
            supported = len(plausible) > 0 and first is not None and first.is_detected and pd.notna(z) and 0.0 <= z <= cfg['touch_max_height_m']
            unique = supported and len(plausible) == 1 and pd.notna(gap) and gap >= cfg['touch_competitor_margin_m']
            status = (
                'No nearby player within radius' if len(plausible) == 0
                else 'Review: height missing or above contact limit' if pd.isna(z) or z > cfg['touch_max_height_m'] or z < 0.0
                else 'Review: ground bounce / touch unresolved' if ground
                else 'Review: candidate tracking extrapolated' if not first.is_detected
                else 'Ambiguous: multiple nearby candidates' if not unique
                else 'Possible aerial touch; attribution unconfirmed' if height_ok
                else 'Possible touch; attribution unconfirmed'
            )
            tid = f'{MATCH_ID}_{p.pass_id}@{f}'
            touch_rows.append(dict(
                match_id=MATCH_ID, match_pass_id=p.match_pass_id, pass_id=p.pass_id, touch_id=tid, **q,
                status=status, nearby_candidates=len(plausible),
                nearest_player_id=int(first.player_id) if first is not None else np.nan,
                nearest_team_id=first.team_id if first is not None else np.nan,
                nearest_distance_m=first.ball_distance_m if first is not None else np.nan,
                second_player_gap_m=gap,
                candidate_player_id=int(first.player_id) if unique and not ground else np.nan,
                intended_receiver_id=p.intended_receiver_id,
            ))
            for rank, r in enumerate(near.itertuples(), 1):
                candidate_rows.append(dict(
                    match_id=MATCH_ID, pass_id=p.pass_id, touch_id=tid, frame=f, rank=rank,
                    player_id=int(r.player_id), shirt=player_label(r.player_id), team_id=int(r.team_id),
                    name=player_lookup.get(int(r.player_id), {}).get('player_name'),
                    distance_m=r.ball_distance_m, detected=r.is_detected,
                    within_radius=r.ball_distance_m <= cfg['touch_radius_m'],
                    is_intended_receiver=r.player_id == p.intended_receiver_id,
                ))

    touch_diagnostics = pd.DataFrame(touch_rows, columns=[
        'match_id', 'match_pass_id', 'pass_id', 'touch_id', 'frame', 'incoming_speed_mps', 'outgoing_speed_mps',
        'turn_degrees', 'velocity_change_mps', 'ball_height_m', 'status', 'nearby_candidates',
        'nearest_player_id', 'nearest_team_id', 'nearest_distance_m', 'second_player_gap_m',
        'candidate_player_id', 'intended_receiver_id'
    ])
    touch_candidates = pd.DataFrame(candidate_rows, columns=[
        'match_id', 'pass_id', 'touch_id', 'frame', 'rank', 'player_id', 'shirt', 'team_id',
        'name', 'distance_m', 'detected', 'within_radius', 'is_intended_receiver'
    ])

    print('  Computed responses; exporting and auditing evidence.', flush=True)
    # --- 7. Per-match export + run_match_audit ---
    assert fixed_horizons.loc[~fixed_horizons.available, ['nearest_distance_change_m', 'static_forward_clearance_change']].isna().all().all()
    match_export_dir = Path(export_root) / f'{MATCH_ID}_{TEAM_ID}'
    match_audit_dir = match_export_dir / 'evidence_audit'
    match_export_dir.mkdir(parents=True, exist_ok=True)

    for name, tbl in [
        ('opponent_pass_attempts', passes), ('reception_responses', responses),
        ('reception_diagnostics', reception_diagnostics), ('options_at_release', release_options),
        ('sequence_context', sequence_context), ('sequence_actions', sequence_actions),
        ('context_events', context_events), ('defender_distances', defender_distances),
        ('touch_diagnostics', touch_diagnostics), ('touch_candidates', touch_candidates),
        ('fixed_horizon_responses', fixed_horizons),
    ]:
        tbl.to_csv(match_export_dir / f'{name}.csv', index=False)

    (match_export_dir / 'config.json').write_text(json.dumps(dict(
        match_id=MATCH_ID, team_id=TEAM_ID, team_name=team_names[TEAM_ID],
        opponent_id=OPPONENT_ID, opponent_name=team_names[OPPONENT_ID],
        unit_overrides=unit_overrides or {}, unit_assignments=assignments, **cfg
    ), indent=2))

    audit_summary, evidence_df, review_sample, sens_df = run_match_audit(
        match_export_dir, match_audit_dir, fps=FPS, opponent_id=OPPONENT_ID, match_id=MATCH_ID, cfg=cfg,
        target_sample_size=36 if keep_tracking else 16
    )

    n_att = len(passes)
    n_linked = int(passes.arrival_frame.notna().sum())
    n_sup = int(passes.reception_supported.sum())
    n_exp = int(passes.sensitivity_expanded_height_supported.sum())
    status_vc = passes.reception_status.value_counts().to_dict()
    coverage_row = dict(
        match_id=MATCH_ID,
        match_label=OPEN_DATA_MATCHES.get(MATCH_ID, f'{team_names[home_id]} vs {team_names[away_id]}'),
        defending_team=team_names[TEAM_ID],
        opponent_team=team_names[OPPONENT_ID],
        tracking_frames=len(frame_info),
        defensive_episodes=len(possession_sequences),
        pass_attempts=n_att,
        linked_receptions=n_linked,
        baseline_supported=n_sup,
        baseline_supported_pct=round(100 * n_sup / max(n_linked, 1), 1),
        expanded_height_supported=n_exp,
        expanded_height_pct=round(100 * n_exp / max(n_linked, 1), 1),
        aerial_review=int(status_vc.get('Review: aerial proximity only', 0)),
        disputed_radius=int(status_vc.get('Disputed: outside reception radius', 0)),
        carrier_conflict=int(status_vc.get('Review: tracking carrier conflict', 0)),
        outcome_conflicts=int(passes.outcome_conflict.sum()),
        central_progressions=int(passes.controlled_central_progression.sum()),
        eligible_responses=int(responses.response_eligible.sum()),
        fixed_05s_avail=int(fixed_horizons[fixed_horizons.horizon_seconds == 0.5].available.sum()),
        fixed_10s_avail=int(fixed_horizons[fixed_horizons.horizon_seconds == 1.0].available.sum()),
        fixed_20s_avail=int(fixed_horizons[fixed_horizons.horizon_seconds == 2.0].available.sum()),
        audit_checks=f"{audit_summary['checks_passed']}/{audit_summary['checks_total']}",
        mean_extrap_defenders_release=round(float(passes.release_extrapolated_players.mean()), 2),
    )

    result = dict(
        coverage_row=coverage_row, passes=passes, responses=responses,
        fixed_horizons=fixed_horizons, reception_diagnostics=reception_diagnostics,
        review_sample=review_sample, sensitivity_df=sens_df, evidence_df=evidence_df,
        touch_diagnostics=touch_diagnostics, export_dir=match_export_dir, audit_dir=match_audit_dir,
    )
    if keep_tracking:
        result['viewer_bundle'] = dict(
            raw=raw, state_by_frame=state_by_frame, assignments=assignments,
            sequence_context=sequence_context, sequence_actions=sequence_actions,
            context_events=context_events, defender_distances=defender_distances,
            touch_candidates=touch_candidates, positions=positions, boundary=boundary,
            movement=movement, forward_space=forward_space, structure=structure,
            player_xy=player_xy, direction_for_period=direction_for_period,
            player_label=player_label,
        )
    else:
        positions.cache_clear()
        structure.cache_clear()
        del raw, tracking, frame_groups, state_table, state_by_frame
        gc.collect()
    return result

