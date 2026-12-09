#!/usr/bin/env python3
"""Figure 4: approved Stage38G estimates, paired gains and joint rebound tests.
Read-only --check; --replace --install publishes verified outputs under the established project paths.
No independently maintained input CSV, simulation, model refitting or changes to frozen results.
"""
import argparse, hashlib, json, os, shutil, tempfile
from itertools import product
from pathlib import Path
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib import font_manager
from matplotlib.colors import LinearSegmentedColormap, TwoSlopeNorm
from matplotlib.patches import Rectangle
from matplotlib.ticker import MaxNLocator, FuncFormatter
from PIL import Image
from scipy.stats import t as student_t

NAME='Figure_04'
BASE=Path('09_Final_Figures_and_Tables')
APPROVED=Path('07_Statistical_Results/Stage39/Current/Approved')
CELL=APPROVED/'Stage38G_Cell_Estimates_CI.csv'
PAIR=APPROVED/'Stage38G_Paired_Contrasts.csv'
PINNED={CELL:'0bb8180cd430bb0d8f3ce985c190e1d79a119feb374b44b7d873370230f7f0de',PAIR:'078d30909f84b685b6f61f9c5721d40bb046dd0475c2628cd7626b980c499d8f'}
CODE=Path('16_Figure_and_Table_Code/02_Main_Figure_Code/Figure_04_Cross_Country_Gain_Reversal.py')
TARGETS=['KR2024','US2015_2016','US2017_Mar2020','US2021_2023']
LABELS=dict(zip(TARGETS,['Korea 2024','US 2015–2016','US 2017–Mar 2020','US 2021–2023']))
DFS=dict(zip(TARGETS,[165,15,25,15]))
ALGS=['M03','M24','M29']; ROLES=['local','cross']; LEVELS=['I3','I5','I7','I9','I10']
METRICS=['brier','auroc','capture_10','capture_20','capture_30','capture_40']
STEPS=[f'{a}->{b}' for a,b in zip(LEVELS,LEVELS[1:])]
TRIPLES=['->'.join(LEVELS[i:i+3]) for i in range(3)]
GRADE='POST_HOC_EXPLORATORY_CONDITIONAL_ON_FROZEN_MODELS'
NAMES={'M03':'Elastic Net','M24':'FT-Transformer','M29':'AutoGluon'}
COL={'M03':'#6286C9','M24':'#9380BF','M29':'#CC83A1'}
BLUE='#6286C9'; ROSE='#CC83A1'; DARK='#303439'; GREY='#87919D'
CAPTION=(
    'Figure 4. Cross-country differences in incremental predictive gains and deterioration–recovery patterns. '
    '(A) All 12 transported-minus-native incremental Brier gain contrasts for the expansion from three to five predictors, across four target populations and three algorithm families. '
    'Incremental gain is the Brier score before expansion minus the Brier score after expansion; negative differences denote smaller gains after transport. '
    'Points show paired estimates and lines show nominal 95% confidence intervals. The nominal P values correspond to the nominal 95% confidence intervals. Holm-adjusted P values can exceed 0.05 even when the nominal interval excludes zero. The gain sign reversal column indicates opposite signs of native and transported gains, a descriptive property distinct from statistical significance. All markers are filled; shape and colour identify algorithm family. '
    'Algorithm families are Elastic Net, Feature Tokenizer + Transformer (FT-Transformer), and AutoGluon. Holm-adjusted P values refer to the original family of all 48 Brier cross-minus-local gain contrasts, not just the 12 displayed contrasts. '
    'All three United States AutoGluon contrasts show opposite gain signs and Holm-adjusted P < 0.001; the same frozen Korea-developed models were evaluated across these periods. '
    '(B) All four of 72 joint deterioration–recovery tests significant after Holm correction, all after transport from Korea to the United States. '
    'Deterioration is the increase in Brier from the first to the intermediate information set; recovery is the decrease from the intermediate to the final set. Bars display signed adjacent Brier changes: positive for deterioration and negative for recovery. The recovery bar is the negative of the reported recovery magnitude. '
    'The joint P value is the maximum of the two one-sided component P values. Recovery need not restore the initial performance. '
    'All displayed differences and changes are multiplied by 1,000. Analyses are conditional on frozen model fits; nominal confidence intervals are not simultaneous intervals. '
    'The complete 48 gain contrasts and 72 joint tests, native and transported gains, and absolute Brier scores for the joint tests are retained in the source data and electronic supplement.'
)

def require(ok,msg):
    if not ok: raise ValueError(msg)
def sha(p):
    h=hashlib.sha256()
    with open(p,'rb') as f:
        for block in iter(lambda:f.read(1024*1024),b''): h.update(block)
    return h.hexdigest()
def keys(d,cols,expected):
    require(set(cols)<=set(d.columns),f'Missing columns {set(cols)-set(d.columns)}')
    a=set(d[cols].itertuples(index=False,name=None))
    require(len(a)==len(d)==len(expected) and a==expected,f'Unexpected/missing/duplicate keys: {cols}, rows={len(d)}')
def numeric(d,cols):
    for c in cols: d[c]=pd.to_numeric(d[c],errors='raise')
    require(np.isfinite(d[cols].to_numpy()).all(),f'Nonfinite fields {cols}')
def close(a,b): return np.allclose(a,b,rtol=1e-8,atol=5e-10)
def holm(p):
    p=np.asarray(p,float); o=np.argsort(p); z=np.empty_like(p); z[o]=np.minimum(1,np.maximum.accumulate(p[o]*np.arange(len(p),0,-1))); return z

def validate(c,p,j):
    c=c.copy();p=p.copy();j=j.copy()
    keys(c,['target','role','algorithm','information_set','metric'],set(product(TARGETS,ROLES,ALGS,LEVELS,METRICS)))
    require(len(p)==1800 and not p.duplicated(['target','metric','family','contrast']).any(),'Expected 1800 unique paired records')
    keys(j,['target','role','algorithm','triple'],set(product(TARGETS,ROLES,ALGS,TRIPLES)))
    c=c[c.metric.eq('brier')].copy();p=p[p.metric.eq('brier')].copy()
    for d in (c,p,j):
        require(d.grade.eq(GRADE).all(),'Unexpected evidence grade')
        require(d.df.eq(d.target.map(DFS)).all(),'Unexpected design degrees of freedom')
    for d in (c,p):
        require(d.status.eq('ESTIMABLE').all(),'Non-estimable Brier record')
        numeric(d,['estimate','se','lower95','upper95'])
        require((d.se>0).all() and (d.lower95<=d.estimate).all() and (d.upper95>=d.estimate).all(),'Invalid estimate/interval/SE')
    require(c.estimate.between(0,1).all(),'Invalid Brier estimate')
    a=p[p.family.eq('adjacent')].copy();t=p[p.family.eq('cross_minus_local_gain')].copy()
    keys(a,['target','contrast'],set((x,f'{r}:{m}:{s}') for x,r,m,s in product(TARGETS,ROLES,ALGS,STEPS)))
    keys(t,['target','contrast'],set((x,f'{m}:{s}') for x,m,s in product(TARGETS,ALGS,STEPS)))
    for d in (a,t):
        numeric(d,['p','p_holm']);require(d.p.between(0,1).all() and d.p_holm.between(0,1).all(),'Invalid P')
        require(close(d.p_holm,holm(d.p)), 'Holm adjustment mismatch for Brier contrast family')
    lookup=c.set_index(['target','role','algorithm','information_set']).estimate
    adj=a.set_index(['target','contrast']).estimate
    for r in a.itertuples():
        role,alg,step=r.contrast.split(':');lo,hi=step.split('->')
        require(close(r.estimate,lookup[r.target,role,alg,lo]-lookup[r.target,role,alg,hi]),f'Adjacent gain mismatch: {r.target} {r.contrast}')
    t[['algorithm','step']]=t.contrast.str.split(':',expand=True)
    t['native_gain']=[adj[x,f'local:{m}:{s}'] for x,m,s in zip(t.target,t.algorithm,t.step)]
    t['transported_gain']=[adj[x,f'cross:{m}:{s}'] for x,m,s in zip(t.target,t.algorithm,t.step)]
    require(close(t.estimate,t.transported_gain-t.native_gain),'Transported-minus-native gain mismatch')
    t['sign_reversal']=t.native_gain*t.transported_gain<0
    t['holm_significant']=t.p_holm<.05
    # Confirm that the interval and nominal P are the same design-based t inference.
    crit=student_t.ppf(.975,t.df)
    require(close(t.lower95,t.estimate-crit*t.se) and close(t.upper95,t.estimate+crit*t.se),'Nominal CI versus t-based inference mismatch')
    require(close(t.p,2*student_t.sf(np.abs(t.estimate/t.se),t.df)),'Nominal P versus t-based inference mismatch')
    t['nominal_ci_excludes_zero']=(t.lower95>0)|(t.upper95<0)
    require((t.nominal_ci_excludes_zero==t.p.lt(.05)).all(),'Nominal CI/P decision mismatch')
    require(not (t.holm_significant & ~t.nominal_ci_excludes_zero).any(),'Holm decision incompatible with nominal CI')
    require(int(t.holm_significant.sum())==18,'Expected 18 Holm-significant Brier gain differences')
    numeric(j,['worsening','recovery','worsening_se','recovery_se','p_worsening','p_recovery','p_joint','p_holm'])
    require(j[['p_worsening','p_recovery','p_joint','p_holm']].apply(lambda x:x.between(0,1)).all().all(),'Invalid joint-test P')
    require(j.worsening_se.gt(0).all() and j.recovery_se.gt(0).all(),'Invalid joint-test SE')
    require(close(j.p_joint,j[['p_worsening','p_recovery']].max(axis=1)) and close(j.p_holm,holm(j.p_joint)),'Joint P or Holm mismatch')
    for i,r in j.iterrows():
        lev=r.triple.split('->'); v=[lookup[r.target,r.role,r.algorithm,k] for k in lev]
        require(close(r.worsening,v[1]-v[0]) and close(r.recovery,v[1]-v[2]),'Joint test vs Brier cell mismatch')
        j.loc[i,['brier_a','brier_b','brier_c']]=v
    flags=j.point_rebound.astype(str).str.lower().map({'true':True,'false':False,'1':True,'0':False})
    require(flags.notna().all() and (flags==((j.worsening>0)&(j.recovery>0))).all(),'Rebound sign flag mismatch')
    j['holm_significant']=j.p_holm<.05
    require(int(flags.sum())==17 and int(j.holm_significant.sum())==4,'Joint test summary differs from manuscript')
    require(((j.worsening>0)&(j.recovery>0))[j.holm_significant].all(),'Significant joint test without deterioration/recovery')
    b=t[(t.algorithm=='M29')&(t.step=='I3->I5')&t.target.ne('KR2024')].copy().set_index('target').loc[TARGETS[1:]].reset_index()
    require(len(b)==3 and b.native_gain.gt(0).all() and b.transported_gain.lt(0).all() and b.p_holm.lt(.001).all(),'Key US reversal results do not match manuscript')
    t['target_order']=t.target.map(TARGETS.index); t['algorithm_order']=t.algorithm.map(ALGS.index);t['step_order']=t.step.map(STEPS.index)
    t=t.sort_values(['target_order','algorithm_order','step_order']).reset_index(drop=True)
    t['displayed_in_panel_A']=t.step.eq('I3->I5')
    j['target_order']=j.target.map(TARGETS.index);j['algorithm_order']=j.algorithm.map(ALGS.index)
    j=j.sort_values(['target_order','algorithm_order','role','triple']).reset_index(drop=True)
    j['displayed_in_panel_B']=j.holm_significant
    return t,b,j

def load(root):
    # Resolve only an exact known filename within the approved snapshot; never search old runs.
    # All three source hashes are pinned to the Stage40 manifest.
    approved=root/APPROVED
    candidates=[p for p in approved.iterdir() if p.is_file() and p.name in ('Stage38G_Joint_Rebound.csv','Joint_Rebound.csv')]
    require(len(candidates)==1,'Expected exactly one Stage38G_Joint_Rebound.csv or Joint_Rebound.csv in Stage39/Current/Approved. Found: '+str([p.name for p in candidates]))
    joint=candidates[0].relative_to(root); sources=[CELL,PAIR,joint]
    hashes={str(s):sha(root/s) for s in sources}
    for p,h in PINNED.items(): require(hashes[str(p)]==h,f'Approved source hash differs from author audit: {p}')
    require(hashes[str(joint)]=='a7d7cd140e7f8249997107f34953c22422834cf5be197be18a0d7ca9d7ab08f8','Joint-test source hash differs from Stage40 manifest')
    t,b,j=validate(*(pd.read_csv(root/s) for s in sources))
    return t,b,j,hashes,joint

def fmt(x,n=2): return f'{x:+.{n}f}'.replace('-','−')
def pformat(x): return '<0.001' if x<.001 else f'{x:.3f}'
def clean(ax):
    for side in ('top','right'): ax.spines[side].set_visible(False)
    for side in ('left','bottom'): ax.spines[side].set_color(GREY);ax.spines[side].set_linewidth(.65)
    ax.tick_params(length=3,width=.6,color=GREY,labelsize=8,pad=3)
def draw(t,b,j,folder,preview=False):
    from matplotlib.lines import Line2D
    from matplotlib.patches import Patch
    font='Arial' if any(f.name=='Arial' for f in font_manager.fontManager.ttflist) else 'Liberation Sans' if any(f.name=='Liberation Sans' for f in font_manager.fontManager.ttflist) else 'DejaVu Sans'
    plt.rcParams.update({'font.family':font,'font.size':7.8,'text.color':DARK,'axes.labelcolor':DARK,'xtick.color':DARK,'ytick.color':DARK,'pdf.fonttype':42,'svg.fonttype':'none','savefig.facecolor':'white','legend.frameon':False,'savefig.bbox':None})
    fig=plt.figure(figsize=(180/25.4,145/25.4),facecolor='white')
    fig.text(.022,.979,'A',fontsize=11,weight='bold',va='top')
    fig.text(.022,.385,'B',fontsize=11,weight='bold',va='top')
    names={'M03':'Elastic Net','M24':'Feature Tokenizer + Transformer','M29':'AutoGluon'}
    marks={'M03':'o','M24':'^','M29':'s'}
    pop=[('Korea','2024'),('United States','2015–2016'),('United States','2017–March 2020'),('United States','2021–2023')]
    a=t[t.step.eq('I3->I5')].copy().reset_index(drop=True)
    keys(a,['target','algorithm'],set(product(TARGETS,ALGS)))
    ax=fig.add_axes([.215,.505,.445,.412]);clean(ax);ax.spines['left'].set_visible(False)
    yy=np.array([i*3.65+k for i in range(4) for k in range(3)])
    ax.set_ylim(yy[-1]+.72,-.72)
    lo=a.lower95.to_numpy()*1000;hi=a.upper95.to_numpy()*1000
    xmin=min(-20,np.floor(lo.min()/5)*5);xmax=max(5,np.ceil(hi.max()/5)*5)
    ax.set_xlim(xmin,xmax);ax.set_xticks(np.arange(xmin,xmax+.001,5))
    ax.axvline(0,color='#677482',lw=.95,ls=(0,(3,3)),zorder=2)
    ax.grid(axis='x',color='#E9EDF2',lw=.45,zorder=0);ax.set_yticks([])
    # Text columns use figure-relative x positions and the exact shared row y coordinates.
    ytrans=ax.get_yaxis_transform()
    def tx(x):return (x-.215)/.445
    # Equal-width table columns; shared y axis ensures exact alignment with the forest rows.
    table=fig.add_axes([.6645,.505,.321,.412],sharey=ax,facecolor='none')
    table.set_xlim(0,3);table.set_axis_off()
    centers=(.5,1.5,2.5)
    headings=('Nominal\nP value','Holm-adjusted\nP value','Gain sign\nreversal')
    header_artists=[table.text(x,1.035,label,transform=table.get_xaxis_transform(),ha='center',va='bottom',multialignment='center',fontsize=7,clip_on=False,linespacing=1.1) for x,label in zip(centers,headings)]
    table_rows=[]
    ax.text(tx(.035),1.035,'Three to five predictors',transform=ax.transAxes,ha='left',va='bottom',fontsize=7,clip_on=False)
    ax.text(.5,1.035,'Nominal 95% confidence intervals',transform=ax.transAxes,ha='center',va='bottom',fontsize=7,clip_on=False)
    for y,r in zip(yy,a.itertuples()):
        v=r.estimate*1000;l=r.lower95*1000;h=r.upper95*1000;c=COL[r.algorithm]
        ax.errorbar(v,y,xerr=[[v-l],[h-v]],fmt=marks[r.algorithm],ms=4.2,mfc=c,mec=c,mew=.8,ecolor=c,elinewidth=1.05,capsize=1.7,capthick=.75,zorder=3)
        labels=(pformat(r.p),pformat(r.p_holm),'Yes' if r.sign_reversal else 'No')
        table_rows.append([table.text(x,y,label,ha='center',va='center',fontsize=7.3,clip_on=False) for x,label in zip(centers,labels)])
    for i,(country,year) in enumerate(pop):
        y=yy[i*3+1]
        ax.text(tx(.035),y-.26,country,transform=ytrans,ha='left',va='center',fontsize=7.5,weight='bold',clip_on=False)
        ax.text(tx(.035),y+.38,year,transform=ytrans,ha='left',va='center',fontsize=7.2,clip_on=False)
        if i<3:
            ax.plot([tx(.035),tx(.974)],[(yy[i*3+2]+yy[(i+1)*3])/2]*2,transform=ytrans,color='#DDE2E9',lw=.6,ls=(0,(2,3)),zorder=0,clip_on=False)
    ax.set_xlabel('Transported − native Brier gain (×1,000)',fontsize=8,labelpad=3)
    h=[Line2D([],[],color=COL[m],marker=marks[m],markerfacecolor=COL[m],markersize=4.2,lw=1.05,label=names[m]) for m in ALGS]
    fig.legend(handles=h,loc='center',bbox_to_anchor=(.5,.424),ncol=3,fontsize=7.5,handlelength=1.5,handletextpad=.5,columnspacing=1.5)
    # B: signed sequential changes, independently arranged below A.
    sel=j[j.holm_significant].copy().reset_index(drop=True)
    require(len(sel)==4 and sel.role.eq('cross').all() and sel.target.ne('KR2024').all(),'Unexpected joint-test selection')
    bx=fig.add_axes([.325,.105,.515,.222]);clean(bx);bx.spines['left'].set_visible(False)
    y=np.arange(4)*1.24;W=sel.worsening.to_numpy()*1000;R=sel.recovery.to_numpy()*1000
    bx.barh(y,W,height=.42,color=ROSE,zorder=3);bx.barh(y,-R,height=.42,color=BLUE,zorder=3)
    lim=max(12,np.ceil(max(W.max(),R.max())+2));bx.set_ylim(y[-1]+.65,-.65);bx.set_xlim(-lim,lim);bx.set_xticks([-10,-5,0,5,10]);bx.set_yticks([])
    bx.grid(axis='x',color='#E9EDF2',lw=.45,zorder=0);bx.axvline(0,color='#677482',lw=.95,zorder=2)
    years=dict(zip(TARGETS[1:],['2015–2016','2017–March 2020','2021–2023']))
    for i,r in enumerate(sel.itertuples()):
        seq=' → '.join(k[1:] for k in r.triple.split('->'))+' predictors'
        bx.text((.035-.325)/.515,y[i]-.21,years[r.target]+' · '+seq,transform=bx.get_yaxis_transform(),ha='left',va='center',fontsize=7.1,clip_on=False)
        bx.text((.035-.325)/.515,y[i]+.21,names[r.algorithm],transform=bx.get_yaxis_transform(),ha='left',va='center',fontsize=7.1,weight='medium',clip_on=False)
        bx.text(W[i]+.25,y[i],fmt(W[i]),ha='left',va='center',fontsize=7.2,clip_on=False)
        bx.text(-R[i]-.25,y[i],fmt(-R[i]),ha='right',va='center',fontsize=7.2,clip_on=False)
        bx.text((.932-.325)/.515,y[i],pformat(r.p_holm),transform=bx.get_yaxis_transform(),ha='center',va='center',fontsize=7.3,clip_on=False)
    bx.text((.035-.325)/.515,1.055,'Korea to United States',transform=bx.transAxes,ha='left',va='bottom',fontsize=7,clip_on=False)
    bx.text((.932-.325)/.515,1.055,'Holm-adjusted\nP value',transform=bx.transAxes,ha='center',va='bottom',fontsize=7,clip_on=False,linespacing=1.1)
    bx.set_xlabel('Signed Brier score change (×1,000)',fontsize=8,labelpad=3)
    fig.legend(handles=[Patch(facecolor=BLUE,label='Recovery'),Patch(facecolor=ROSE,label='Deterioration')],loc='center',bbox_to_anchor=(.58,.025),ncol=2,fontsize=7.5,handlelength=1.3,handletextpad=.5,columnspacing=1.4)
    fig.canvas.draw()
    renderer=fig.canvas.get_renderer()
    def center_x(artist):
        box=artist.get_window_extent(renderer);return (box.x0+box.x1)/2
    header_x=np.array([center_x(artist) for artist in header_artists])
    require(np.allclose(np.diff(header_x),np.diff(header_x)[0],rtol=0,atol=.01),'Unequal Panel A table column spacing')
    for y,artists in zip(yy,table_rows):
        require(np.allclose([center_x(artist) for artist in artists],header_x,rtol=0,atol=.01),'Panel A table header/body x alignment mismatch')
        require(abs(table.transData.transform((0,y))[1]-ax.transData.transform((0,y))[1])<.01,'Panel A table/forest row alignment mismatch')
    print('[PASS] Panel A: three equal-width columns; all 36 data cells aligned with header centers and forest rows.')
    folder=Path(folder);folder.mkdir(parents=True,exist_ok=True)
    if preview:fig.savefig(folder/'Figure_04_Layout.png',dpi=200)
    else:
        for ext in ('pdf','svg','png','tiff'):
            kw={'dpi':600} if ext in ('png','tiff') else {}
            if ext=='tiff':kw['pil_kwargs']={'compression':'tiff_lzw'}
            fig.savefig(folder/f'{NAME}.{ext}',**kw)
        for ext in ('png','tiff'):
            with Image.open(folder/f'{NAME}.{ext}') as img:
                require(abs(img.width-180/25.4*600)<2 and abs(img.height-145/25.4*600)<2 and all(abs(x-600)<1 for x in img.info.get('dpi',(0,0))),'Invalid raster dimensions/DPI');img.verify()
    plt.close(fig);return font

def publish(root,mapping):
    # Transaction-like publish: backup existing named destinations and roll back on error.
    with tempfile.TemporaryDirectory(prefix='.figure04_commit_',dir=root/BASE) as tmp:
        tmp=Path(tmp);backup={};prepared={};changed=[]
        for i,(src,dest) in enumerate(mapping):
            require(dest.resolve().is_relative_to(root) and not dest.is_symlink(),'Unsafe output path')
            dest.parent.mkdir(parents=True,exist_ok=True)
            new=tmp/f'new_{i}';shutil.copy2(src,new);prepared[dest]=new
            if dest.exists():
                require(dest.is_file(),'Destination not a regular file');old=tmp/f'old_{i}';shutil.copy2(dest,old);backup[dest]=old
        try:
            for dest,new in prepared.items():os.replace(new,dest);changed.append(dest)
        except BaseException:
            for dest in reversed(changed):
                if dest in backup:os.replace(backup[dest],dest)
                else:dest.unlink(missing_ok=True)
            raise

def main():
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('--root',type=Path,default=Path.cwd());ap.add_argument('--check',action='store_true');ap.add_argument('--replace',action='store_true');ap.add_argument('--install',action='store_true');args=ap.parse_args();root=args.root.resolve()
    t,b,j,hashes,joint=load(root)
    print('[PASS] 120 Brier cells; 96 adjacent contrasts; 48 transported-minus-native contrasts; 18 Holm-significant; 72 joint tests; 4 Holm-significant.')
    print('[PASS] Adjacent gains, T, W, R and Holm adjustments agree with approved source records.')
    print('[PASS] All 48 nominal confidence intervals and two-sided P values agree with design-based t inference; Holm correction verified separately.')
    for path,h in hashes.items():print('[SOURCE]',path,h)
    if args.check: print('[PASS] Read-only check; no files changed.');return
    require((root/BASE).is_dir() and (root/CODE.parent).is_dir(),'Existing project output or code directory missing')
    files={f'{NAME}.{e}':BASE/'01_Main_Figures'/NAME/f'{NAME}.{e}' for e in ('svg','pdf','png','tiff')}
    for suffix in ('Gain_Contrasts','US_AutoGluon_Reversals','Joint_Tests'):
        files[f'{NAME}_{suffix}.csv']=BASE/'05_Figure_Source_Data'/NAME/f'{NAME}_{suffix}.csv'
    files.update({f'{NAME}_Caption.txt':BASE/'06_Figure_Legends'/f'{NAME}_Caption.txt',f'{NAME}_QC_Report.json':BASE/'07_Figure_Quality_Reports'/f'{NAME}_QC_Report.json',f'{NAME}_Manifest.json':BASE/'08_Figure_Table_Manifest'/f'{NAME}_Manifest.json'})
    require(args.replace or not any((root/p).exists() for p in files.values()),'Existing outputs: use --replace')
    require(not args.install or args.replace or not (root/CODE).exists(),'Existing script: use --replace --install')
    with tempfile.TemporaryDirectory(prefix='.figure04_render_',dir=root/BASE) as tmp:
        f=Path(tmp);font=draw(t,b,j,f)
        for d,suffix in [(t,'Gain_Contrasts'),(b,'US_AutoGluon_Reversals'),(j,'Joint_Tests')]:d.to_csv(f/f'{NAME}_{suffix}.csv',index=False,float_format='%.17g')
        (f/f'{NAME}_Caption.txt').write_text(CAPTION+'\n',encoding='utf-8')
        qc={'status':'PASS','source_hashes':hashes,'joint_hash_pinned':True,'joint_validation':'exact 72 keys, cell-derived W/R, max component P, Holm correction, 17 directional and 4 significant patterns','brier_cells':120,'adjacent_contrasts':96,'transport_gain_contrasts':48,'holm_significant_gain_contrasts':18,'joint_tests':72,'holm_significant_joint_tests':4,'font':font,'panels':2,'figure_mm':[180,145],'panel_A_selection':'All 12 three-to-five predictor contrasts, nominal confidence intervals; Holm family retains 48 contrasts','panel_B_selection':'All 4 of 72 Holm-significant joint tests','display_scale':'Brier ×1000; B shows signed changes (+worsening, −recovery)','nominal_inference_validation':'All 48 t-based confidence intervals, nominal P values and Holm decisions checked; gain sign reversal reported separately','panel_A_table_alignment':'Equal-width columns; rendered header/body centers and forest row coordinates verified','visual_review':'author approval required','limitations':'No re-estimation of variance; all three source hashes pinned to Stage40 manifest.'}
        (f/f'{NAME}_QC_Report.json').write_text(json.dumps(qc,indent=2)+'\n',encoding='utf-8')
        script=Path(__file__).resolve();manifest={'figure':NAME,'sources':hashes,'script_sha256':sha(script),'files':[{'path':str(p),'sha256':sha(f/n)} for n,p in files.items() if not n.endswith('_Manifest.json')]}
        if args.install:manifest['script_path']=str(CODE)
        (f/f'{NAME}_Manifest.json').write_text(json.dumps(manifest,indent=2)+'\n',encoding='utf-8')
        require(all(sha(root/p)==h for p,h in hashes.items()),'Approved source changed during rendering')
        mapping=[(f/n,root/p) for n,p in files.items()]
        if args.install and script!=(root/CODE).resolve():mapping.append((script,root/CODE))
        publish(root,mapping)
    print('[PASS] Figure 4 published. Approved sources unchanged.')
    for p in files.values():print(p)
if __name__=='__main__':
    try:main()
    except (ValueError,OSError,KeyError,TypeError) as exc:raise SystemExit('[STOP] '+str(exc))
