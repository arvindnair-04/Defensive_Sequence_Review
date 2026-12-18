"""One entry point for analysis, audit, submission figures and local review pages."""
from pathlib import Path
import argparse
import gc
import json
import hashlib
import platform
import importlib.metadata
from src.defensive_positioning import AUCKLAND_MATCHES,CONFIG,run_match_pipeline
from src.sequence_review import build_sequence_cards,make_review_page,write_review_index
from src.reporting import generate_outputs,plot_cases

ROOT=Path(__file__).resolve().parent

def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--data-dir',type=Path,default=ROOT/'skillcorner_data')
    parser.add_argument('--output-dir',type=Path,default=ROOT/'outputs')
    parser.add_argument('--matches',nargs='+',type=int,default=[m for m,_ in AUCKLAND_MATCHES])
    parser.add_argument('--team-id',type=int,default=4177)
    args=parser.parse_args(argv)
    if len(args.matches)!=len(set(args.matches)):parser.error('Match IDs must be unique.')
    args.output_dir = args.output_dir.resolve()
    args.data_dir = args.data_dir.resolve()
    args.output_dir.mkdir(parents=True,exist_ok=True)
    figures = args.output_dir/'figures'; figures.mkdir(exist_ok=True)
    docs = args.output_dir/'docs'; docs.mkdir(exist_ok=True)
    results=[];cards=[];links=[];manifest={}
    for mid in args.matches:
        print(f'Processing match {mid}, defending team {args.team_id}',flush=True)
        res=run_match_pipeline(mid,team_id=args.team_id,cfg=CONFIG,export_root=args.output_dir,keep_tracking=True,data_root=args.data_dir)
        card=build_sequence_cards(res);card.to_csv(res['export_dir']/'sequence_cards.csv',index=False)
        page=make_review_page(res,card)
        plot_cases(res,card,figures/'fig2_sequence_examples.png')
        links.append((mid,args.team_id,res['coverage_row']['opponent_team']))
        print(f"  {len(card)} cards; {len(res['review_sample'])} sampled clips. Review: {page}",flush=True)
        for f in (args.data_dir/str(mid)).glob('*'):
            if f.is_file():manifest[f'{mid}/{f.name}']={'bytes':f.stat().st_size,'sha256':hashlib.sha256(f.read_bytes()).hexdigest()}
        vb=res.pop('viewer_bundle');vb['positions'].cache_clear();vb['structure'].cache_clear();del vb
        results.append(res);cards.append(card);gc.collect()
    summary=generate_outputs(results,cards,args.output_dir,figures,docs)
    index=write_review_index(args.output_dir,links)
    manifest={'config':CONFIG,'sources':manifest,'python':platform.python_version(),'packages':{x:importlib.metadata.version(x) for x in ['numpy','pandas','matplotlib']}}
    (args.output_dir/'run_manifest.json').write_text(json.dumps(manifest,indent=2))
    print(json.dumps(summary,indent=2));print('Review index:',index)
    return summary

if __name__=='__main__':
    try:
        main()
    except (OSError, ValueError) as error:
        raise SystemExit(f'Run stopped: {error}\nSee docs/SETUP.md for recovery instructions.')
