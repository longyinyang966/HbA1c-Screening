#!/usr/bin/env python3
"""Figure 3: plot approved five-level Brier trajectories directly from Stage39.
--check: read-only source audit; --replace --install: publish after successful render.
No model fitting, simulation, intermediate input CSV or modifications to statistical sources.
"""
import argparse, hashlib, json, math, os, shutil, tempfile
from pathlib import Path
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib import font_manager
from matplotlib.lines import Line2D
from matplotlib.ticker import MaxNLocator, FormatStrFormatter
from PIL import Image

NAME = 'Figure_03'
BASE = Path('09_Final_Figures_and_Tables')
SOURCE = Path('07_Statistical_Results/Stage39/Current/Approved/Stage38G_Cell_Estimates_CI.csv')
# SHA256 recorded in the author's read-only local source inspection.
EXPECTED_SHA256 = '0bb8180cd430bb0d8f3ce985c190e1d79a119feb374b44b7d873370230f7f0de'
CODE = Path('16_Figure_and_Table_Code/02_Main_Figure_Code/Figure_03_Nonmonotonic_Information_Expansion.py')
TARGETS = ['KR2024','US2015_2016','US2017_Mar2020','US2021_2023']
LABELS = dict(zip(TARGETS,['Korea 2024','United States 2015–2016','United States 2017–March 2020','United States 2021–2023']))
DFS = dict(zip(TARGETS,[165,15,25,15]))
ROLES = ['local','cross']
ALGORITHMS = ['M03','M24','M29']
LEVELS = ['I3','I5','I7','I9','I10']
METRICS = ['brier','auroc','capture_10','capture_20','capture_30','capture_40']
GRADE = 'POST_HOC_EXPLORATORY_CONDITIONAL_ON_FROZEN_MODELS'
STYLES = {'M03':('Elastic Net','#6286C9','o'), 'M24':('Feature Tokenizer + Transformer','#9380BF','^'), 'M29':('AutoGluon','#CC83A1','s')}
CAPTION = ('Figure 3. Non-monotonic predictive performance during clinical information expansion. '
           'Survey-weighted Brier scores are shown for three fixed algorithm families across five nested non-laboratory information sets (I3, I5, I7, I9 and I10, containing 3, 5, 7, 9 and 10 predictors, respectively). '
           'Rows represent four temporal evaluation populations; columns represent native models and directly transported models. '
           'Panels A–H display all 24 trajectories and 120 estimates in common F4 evaluation domains. '
           'Solid lines indicate native models; dashed lines indicate directly transported models without recalibration. '
           'Colours and marker shapes identify algorithm families. Filled markers denote the lowest observed Brier score within each population–algorithm–model-role trajectory (all tied minima, if any); open markers denote other estimates. Filled markers do not indicate statistical significance or established superiority. '
           'For Korea 2024, transported models were developed in the United States; for the three United States evaluation populations, transported models were developed in Korea. '
           'Both panels within each row share an identical vertical scale; scales differ between rows to accommodate cohort-specific observed Brier score ranges. Lower Brier scores indicate lower prediction error. '
           'Nominal 95% confidence intervals for the cell estimates are provided in the accompanying source data; paired incremental contrasts are reported separately. '
           'These extended analyses are conditional on frozen model fits and use fixed algorithm-family training protocols, not identical fitted parameters.')

def require(ok, msg):
    if not ok: raise ValueError(msg)

def sha(path):
    h=hashlib.sha256()
    with path.open('rb') as f:
        for block in iter(lambda:f.read(1024*1024),b''): h.update(block)
    return h.hexdigest()

def validate(frame):
    cols=['target','role','algorithm','information_set','grade','metric','estimate','se','df','lower95','upper95','status']
    require(set(cols)<=set(frame.columns), f'Missing fields: {sorted(set(cols)-set(frame.columns))}')
    require(len(frame)==720, f'Expected 720 approved records, found {len(frame)}')
    keys=['target','role','algorithm','information_set','metric']
    from itertools import product
    expected=set(product(TARGETS,ROLES,ALGORITHMS,LEVELS,METRICS))
    actual=set(frame[keys].itertuples(index=False,name=None))
    require(len(actual)==720 and actual==expected, 'Missing, duplicate or unexpected approved cell keys')
    d=frame.loc[frame.metric.eq('brier'),cols].copy()
    require(len(d)==120,'Expected 120 Brier estimates')
    require(d.grade.eq(GRADE).all() and d.status.eq('ESTIMABLE').all(),'Unexpected grade or estimation status')
    for c in ['estimate','se','df','lower95','upper95']:
        d[c]=pd.to_numeric(d[c],errors='raise')
    require(np.isfinite(d[['estimate','se','df','lower95','upper95']].to_numpy()).all(),'Nonfinite Brier value/interval/SE/df')
    require(d.estimate.between(0,1).all() and d.se.gt(0).all() and d.lower95.le(d.estimate).all() and d.upper95.ge(d.estimate).all(),'Invalid Brier estimate or interval')
    require(d.df.eq(d.target.map(DFS)).all(),'Design df mismatch')
    d['source_country']=np.where(d.role.eq('local'),np.where(d.target.eq('KR2024'),'KR','US'),np.where(d.target.eq('KR2024'),'US','KR'))
    d['panel']=d.apply(lambda r:chr(65+2*TARGETS.index(r.target)+ROLES.index(r.role)),axis=1)
    d['observed_minimum']=False
    d['non_monotonic_trajectory']=False
    d['positive_I3_to_I5_gain']=False
    counts={r:{'trajectories':0,'non_monotonic':0,'I3_to_I5_improved':0} for r in ROLES}
    for t in TARGETS:
        for role in ROLES:
            for alg in ALGORITHMS:
                g=d.loc[d.target.eq(t)&d.role.eq(role)&d.algorithm.eq(alg)].set_index('information_set').loc[LEVELS]
                v=g.estimate.to_numpy(); delta=np.diff(v)
                nonmono=bool((delta>0).any() and (delta<0).any()); gain=bool(v[0]>v[1])
                mask=d.target.eq(t)&d.role.eq(role)&d.algorithm.eq(alg)
                d.loc[mask,'observed_minimum']=d.loc[mask,'estimate'].eq(v.min())
                d.loc[mask,'non_monotonic_trajectory']=nonmono
                d.loc[mask,'positive_I3_to_I5_gain']=gain
                counts[role]['trajectories']+=1; counts[role]['non_monotonic']+=int(nonmono); counts[role]['I3_to_I5_improved']+=int(gain)
    require(counts['local']=={'trajectories':12,'non_monotonic':10,'I3_to_I5_improved':12} and counts['cross']=={'trajectories':12,'non_monotonic':12,'I3_to_I5_improved':2},f'Approved trajectory summary differs from manuscript: {counts}')
    d['_target']=d.target.map({t:i for i,t in enumerate(TARGETS)})
    d['_role']=d.role.map({r:i for i,r in enumerate(ROLES)})
    d['_algorithm']=d.algorithm.map({a:i for i,a in enumerate(ALGORITHMS)})
    d['_level']=d.information_set.map({l:i for i,l in enumerate(LEVELS)})
    d=d.sort_values(['_target','_role','_algorithm','_level']).drop(columns=['_target','_role','_algorithm','_level']).reset_index(drop=True)
    return d,counts

def load(root):
    path=root/SOURCE
    require(path.is_file(),f'Missing approved source: {path}')
    h=sha(path)
    require(h==EXPECTED_SHA256,f'Approved source hash differs from author-audited release. Expected {EXPECTED_SHA256}; actual {h}. Review release before drawing.')
    d,counts=validate(pd.read_csv(path))
    require(sha(path)==h,'Source changed during read')
    d['source_relative_path']=str(SOURCE); d['source_sha256']=h
    return d,counts,h

def draw(d, folder, preview_only=False):
    available={f.name for f in font_manager.fontManager.ttflist}
    font=next((x for x in ['Arial','Helvetica','Liberation Sans','DejaVu Sans'] if x in available),'DejaVu Sans')
    plt.rcParams.update({'font.family':font,'font.size':8.5,'pdf.fonttype':42,'svg.fonttype':'none','axes.unicode_minus':True,'savefig.facecolor':'white','axes.labelcolor':'#303439','xtick.color':'#303439','ytick.color':'#303439'})
    dark='#303439'; axis='#7B838D'; muted='#626A72'
    fig,axes=plt.subplots(4,2,figsize=(180/25.4,192/25.4),sharey='row',facecolor='white')
    fig.subplots_adjust(left=.135,right=.977,bottom=.195,top=.907,wspace=.25,hspace=.52)
    for j,role in enumerate(ROLES):
        bb=axes[0,j].get_position()
        fig.text((bb.x0+bb.x1)/2,.969,['Native models','Directly transported models'][j],ha='center',va='center',fontsize=10,weight='bold',color=dark)
    for i,t in enumerate(TARGETS):
        vals=d.loc[d.target.eq(t),'estimate'].to_numpy()
        vmin,vmax=vals.min(),vals.max(); span=max(vmax-vmin,.001)
        lo=vmin-.11*span; hi=vmax+.13*span
        for j,role in enumerate(ROLES):
            ax=axes[i,j]; ax.set_facecolor('white')
            ax.set_xlim(-.22,4.22); ax.set_ylim(lo,hi)
            ax.set_xticks(range(5),LEVELS)
            ax.yaxis.set_major_locator(MaxNLocator(nbins=4,steps=[1,2,2.5,5,10]))
            ax.yaxis.set_major_formatter(FormatStrFormatter('%.4f') if span < .012 else FormatStrFormatter('%.3f'))
            ax.tick_params(axis='both',labelsize=8,length=2.5,width=.65,color=axis,pad=2.5)
            ax.tick_params(axis='y',labelleft=True)
            for side in ['top','right']: ax.spines[side].set_visible(False)
            for side in ['left','bottom']: ax.spines[side].set_color(axis); ax.spines[side].set_linewidth(.65)
            ax.grid(axis='y',color='#E7E9ED',linewidth=.45,zorder=0)
            ax.set_axisbelow(True)
            ax.text(-.08,1.10,chr(65+2*i+j),transform=ax.transAxes,ha='left',va='bottom',fontsize=10,weight='bold',color=dark)
            ax.set_title(LABELS[t],fontsize=8.7,pad=7,color=dark)
            for alg in ALGORITHMS:
                label,c,m=STYLES[alg]
                g=d.loc[d.target.eq(t)&d.role.eq(role)&d.algorithm.eq(alg)].set_index('information_set').loc[LEVELS]
                y=g.estimate.to_numpy(); x=np.arange(5); mask=g.observed_minimum.to_numpy(dtype=bool)
                ax.plot(x,y,color=c,marker=m,ms=4.3,mfc='white',mec=c,mew=1.05,lw=1.4,ls='-' if role=='local' else (0,(4,2.4)),zorder=3)
                ax.plot(x[mask],y[mask],ls='none',marker=m,ms=4.3,mfc=c,mec=c,mew=1.05,zorder=5)
    center=(axes[0,0].get_position().x0+axes[0,1].get_position().x1)/2
    fig.supylabel('Survey-weighted Brier score',x=.017,y=(axes[0,0].get_position().y1+axes[-1,0].get_position().y0)/2,fontsize=9.5,color=dark)
    fig.supxlabel('Nested information sets',x=center,y=.145,fontsize=9.5,color=dark)
    alg_handles=[Line2D([0],[0],color=c,marker=m,mfc='white',mec=c,mew=1.05,lw=0,ms=4.5,label=label) for label,c,m in STYLES.values()]
    fig.legend(handles=alg_handles,loc='center',bbox_to_anchor=(center,.103),ncol=3,frameon=False,handlelength=1.15,columnspacing=1.25,fontsize=8.2)
    role_handles=[Line2D([0],[0],color=dark,lw=1.35,ls='-',label='Native models'),Line2D([0],[0],color=dark,lw=1.35,ls=(0,(4,2.4)),label='Directly transported models')]
    fig.legend(handles=role_handles,loc='center',bbox_to_anchor=(center,.067),ncol=2,frameon=False,handlelength=2.4,columnspacing=2.0,fontsize=8.2)
    fill_handles=[Line2D([0],[0],color=dark,marker='o',mfc=dark,mec=dark,lw=0,ms=4.5,label='Lowest observed Brier score'),Line2D([0],[0],color=dark,marker='o',mfc='white',mec=dark,lw=0,ms=4.5,label='Other estimates')]
    fig.legend(handles=fill_handles,loc='center',bbox_to_anchor=(center,.033),ncol=2,frameon=False,handlelength=1.15,columnspacing=1.6,fontsize=8.2)
    fig.canvas.draw()
    require(len(fig.axes)==8,'Expected eight panels')
    require(all(len(ax.lines)==6 for ax in fig.axes),'Each panel must contain three trajectories and three minimum-marker layers')
    for i,t in enumerate(TARGETS):
        require(axes[i,0].get_ylim()==axes[i,1].get_ylim(),'Unequal within-cohort scales')
        for j,role in enumerate(ROLES):
            for k,alg in enumerate(ALGORITHMS):
                g=d.loc[d.target.eq(t)&d.role.eq(role)&d.algorithm.eq(alg)].set_index('information_set').loc[LEVELS]
                y=g.estimate.to_numpy(); mask=y==y.min()
                line,minimum=axes[i,j].lines[2*k:2*k+2]
                require(np.array_equal(line.get_ydata(),y),'Trajectory data changed')
                require(np.array_equal(minimum.get_ydata(),y[mask]) and np.array_equal(minimum.get_xdata(),np.flatnonzero(mask)),'Minimum-marker mismatch')
    require(abs(fig._supxlabel.get_position()[0]-center)<1e-10,'Horizontal axis label misaligned')
    if preview_only:
        fig.savefig(folder/'Figure_03_Layout.png',dpi=220)
    else:
        for ext in ('svg','pdf','png','tiff'):
            kw={'dpi':600} if ext in ('png','tiff') else {}
            if ext=='tiff': kw['pil_kwargs']={'compression':'tiff_lzw'}
            fig.savefig(folder/f'{NAME}.{ext}',**kw)
        for ext in ('png','tiff'):
            with Image.open(folder/f'{NAME}.{ext}') as im:
                require(im.width>=4200 and im.height>=4500,'Unexpected raster dimensions')
                require(all(abs(x-600)<1 for x in im.info.get('dpi',(0,0))),'Unexpected raster DPI')
                im.verify()
    plt.close(fig)
    return font

def publish(root,mapping,obsolete):
    # All destinations are exact Figure_03 paths. Restore previous files if commit raises.
    with tempfile.TemporaryDirectory(prefix='.figure03_commit_',dir=root/BASE) as tx:
        work=Path(tx); backups={}; changed=[]; prepared={}
        for i,(src,dest) in enumerate(mapping):
            dest.parent.mkdir(parents=True,exist_ok=True)
            require(dest.resolve().is_relative_to(root),'Unsafe output path outside project')
            tmp=work/f'new_{i}'; shutil.copy2(src,tmp); prepared[dest]=tmp
        for i,dest in enumerate(list(prepared)+obsolete):
            if dest.exists() or dest.is_symlink():
                require(dest.is_file() and not dest.is_symlink(),f'Unsafe output path {dest}')
                backup=work/f'old_{i}'; shutil.copy2(dest,backup); backups[dest]=backup
        try:
            for dest,tmp in prepared.items(): os.replace(tmp,dest); changed.append(dest)
            for dest in obsolete:
                if dest.exists(): dest.unlink(); changed.append(dest)
        except BaseException:
            for dest in reversed(changed):
                if dest in backups: os.replace(backups[dest],dest)
                else: dest.unlink(missing_ok=True)
            raise

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--root',type=Path,default=Path.cwd()); ap.add_argument('--check',action='store_true'); ap.add_argument('--replace',action='store_true'); ap.add_argument('--install',action='store_true')
    args=ap.parse_args(); root=args.root.resolve()
    d,counts,h=load(root)
    print('[PASS] Approved source SHA256:',h)
    print('[PASS] 720 complete approved cell keys; 120 Brier estimates; design df, intervals, grade and status checked.')
    for role,c in counts.items(): print(f'[PASS] {role}: {c}')
    if args.check: print('[PASS] Read-only audit; no output changed.'); return
    require((root/BASE).is_dir() and (root/CODE.parent).is_dir(),'Expected project output/code directories missing')
    output={f'{NAME}.{e}':BASE/'01_Main_Figures'/NAME/f'{NAME}.{e}' for e in ('svg','pdf','png','tiff')}
    output.update({f'{NAME}_Source_Data.csv':BASE/'05_Figure_Source_Data'/NAME/f'{NAME}_Source_Data.csv',f'{NAME}_Caption.txt':BASE/'06_Figure_Legends'/f'{NAME}_Caption.txt',f'{NAME}_QC_Report.json':BASE/'07_Figure_Quality_Reports'/f'{NAME}_QC_Report.json',f'{NAME}_Manifest.json':BASE/'08_Figure_Table_Manifest'/f'{NAME}_Manifest.json'})
    obsolete=root/BASE/'05_Figure_Source_Data'/NAME/f'{NAME}_Input.csv'
    require(args.replace or not any((root/p).exists() for p in output.values()),'Existing Figure 3 outputs; use --replace to overwrite')
    require(not args.install or args.replace or not (root/CODE).exists(),'Existing script; use --replace --install')
    with tempfile.TemporaryDirectory(prefix='.figure03_render_',dir=root/BASE) as tmp:
        folder=Path(tmp); font=draw(d,folder)
        d.to_csv(folder/f'{NAME}_Source_Data.csv',index=False,encoding='utf-8',float_format='%.17g')
        (folder/f'{NAME}_Caption.txt').write_text(CAPTION+'\n',encoding='utf-8')
        report={'status':'PASS','source':{'path':str(SOURCE),'sha256':h},'source_records':720,'plotted_estimates':120,'panels':8,'trajectory_counts':counts,'font':font,'font_fallback':font!='Arial','checks':['author-audited source SHA256','exact 720 unique approved keys','120 estimable finite Brier rows with nominal CI/SE','design df','trajectory summary agrees with manuscript','eight panels, three trajectories per panel, exact minimum markers, shared within-row scales, centered axis label, raster dimensions/DPI'],'display':'role-specific panels; native solid and transported dashed; filled markers are observed trajectory minima, open markers are other estimates; nominal cell CIs in source CSV; shared y-axis within target row','limitations':'Uses approved estimates without refitting or independently recomputing variance. Author visual approval required.'}
        (folder/f'{NAME}_QC_Report.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
        script=Path(__file__).resolve()
        manifest={'figure':NAME,'sources':{str(SOURCE):h},'script_sha256':sha(script),'files':[{'path':str(p),'sha256':sha(folder/n)} for n,p in output.items() if not n.endswith('_Manifest.json')]}
        if args.install: manifest['script_path']=str(CODE)
        (folder/f'{NAME}_Manifest.json').write_text(json.dumps(manifest,indent=2)+'\n',encoding='utf-8')
        require(sha(root/SOURCE)==h,'Approved source changed during rendering; no publish')
        mapping=[(folder/n,root/p) for n,p in output.items()]
        if args.install and script!=(root/CODE).resolve(): mapping.append((script,root/CODE))
        publish(root,mapping,[obsolete] if args.replace else [])
    print('[PASS] Figure 3 published; approved statistical source unchanged.')
    for p in output.values(): print(p)
    if args.install: print(CODE)
    if font!='Arial': print('[NOTE] Arial unavailable; using '+font)

if __name__=='__main__':
    try: main()
    except (ValueError,OSError,KeyError,TypeError) as exc: raise SystemExit('[STOP] '+str(exc))
