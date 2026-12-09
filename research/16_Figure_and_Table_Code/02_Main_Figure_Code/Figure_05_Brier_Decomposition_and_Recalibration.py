#!/usr/bin/env python3
"""Figure 5: frozen Brier decomposition and independent recalibration.
Read-only --check; --replace --install publishes only after validation/render.
No simulated data, refitting or separately maintained input CSV.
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
from matplotlib.lines import Line2D
from matplotlib.patches import Patch
from matplotlib.ticker import MaxNLocator, FormatStrFormatter, MultipleLocator
from PIL import Image

NAME='Figure_05'
BASE=Path('09_Final_Figures_and_Tables')
CODE=Path('16_Figure_and_Table_Code/02_Main_Figure_Code/Figure_05_Brier_Decomposition_and_Recalibration.py')
CURRENT=Path('07_Statistical_Results/Stage39/Current')
ST33=Path('07_Statistical_Results/Stage33/Stage33_20261119T160045_419235Z')
SOURCES={
 'decomposition':(CURRENT/'Exploratory/Stage38G_Brier_Decomposition_Calibration.csv','0b38f8e9a4d7046bfba8173b6c773a846d58938398c1c155aa70cc694dc1f213'),
 'cells':(CURRENT/'Approved/Stage38G_Cell_Estimates_CI.csv','0bb8180cd430bb0d8f3ce985c190e1d79a119feb374b44b7d873370230f7f0de'),
 'parameters':(ST33/'M1_M2_Parameters.csv','28d8c742b955dcf7d9dedd36c8b29c0b4db55c10cafc94443a2ac57d4c6b17dd'),
 'validation':(ST33/'Update_Validation.csv','72990661fcbd514baecbbf10e4176060235be2d24aa63ef114d83ee0d219d68e'),
 'kr_inference':(ST33/'KR2024_Stage33_R_Design_Metrics.csv','e67d584a232e726f6e51fe55cce8d8d72b61e84c99ffdbcfaa925f6e81a9bd3e'),
 'corrected_us':(CURRENT/'Approved/Stage33_Corrected_US2021_2023_Stage33_R_Design_Metrics.csv','686175ef53c558b24fa3cea7177004ab37dfe621bc0bc5ff69c8229e14c065a3'),
 'native':(CURRENT/'Reporting/Stage39_Local_Strategy_Performance.csv','16aec1366a0c6b2be8d6709092459e098cc59fab26ddc85cc62a00d85a884d4e')}
TARGETS=['KR2024','US2021_2023']; LEVELS=['I3','I5','I7','I9','I10']; STRATEGIES=['I5','I7','I10']; METHODS=['M0','M1','M2']; ALL_TARGETS=['KR2024','US2015_2016','US2017_Mar2020','US2021_2023']; ALGS=['M03','M24','M29']
COLORS={'I5':'#6286C9','I7':'#9380BF','I10':'#CC83A1'}; MARKERS={'I5':'o','I7':'^','I10':'s'}
DARK='#303439'; GREY='#88919D'; MUTED='#5C6571'; TOL=2e-10
CAPTION=('Figure 5. Prediction error decomposition and recalibration. '
 '(A) Adjacent changes (new minus preceding information set) in survey-weighted grouped Brier components for Korea-developed AutoGluon models transported to NHANES 2021–2023. I3, age, body mass index and waist circumference; I5, I3 plus sex and current smoking; I7, I5 plus education and physician-diagnosed hypertension history; I9, I7 plus systolic and diastolic blood pressure; I10, I9 plus daily sedentary time. For the grouped decomposition (probability-bin width 0.1), Brier = uncertainty − resolution + reliability + within-bin residual. Uncertainty is constant on the common evaluation population; hence ΔBrier = Δreliability − Δresolution + Δwithin-bin residual. Each horizontal lollipop shows a signed component change or the observed Brier change (the signed sum of the three components). Dark markers denote the total observed Brier change. Negative resolution denotes the signed change in the negative resolution term (−Δresolution). Values are multiplied by 1,000. Negative changes indicate lower prediction error; positive changes indicate higher prediction error. Component changes are descriptive. '
 '(B) Survey-weighted paired Brier reductions relative to direct transport, 1,000 × [Brier(M0) − Brier(method)], for the independently selected five-, seven- and ten-predictor strategies (S5, S7 and S10). US-to-Korea models are evaluated in KNHANES 2024 and Korea-to-US models in NHANES 2021–2023. M0, direct transport (zero reference); M1, intercept-only recalibration; M2, intercept-and-slope recalibration. Blue (M1) and purple (M2) horizontal lollipops show paired point estimates. Nominal 95% survey-design confidence intervals are retained in the source data and Supplementary Table S6, not plotted; these intervals condition on estimated update coefficients and are not multiplicity-adjusted. Grey dashed lollipops with open circles (native model benchmark) show Brier(M0) minus Brier of the corresponding target-domain locally developed strategy on the same evaluation population, multiplied by 1,000 (point-estimate reference, not a bound or additional recalibration step). Positive reductions indicate lower prediction error. Numeric labels give point estimates for M1, M2 and the native reference. For US-to-Korea S7, both reductions were small (0.19 and 0.11 Brier units × 1,000 for M1 and M2, respectively); the M2 nominal 95% confidence interval included zero. Independent update populations are KNHANES 2022–2023 and NHANES 2015–2016, respectively. The latest US intervals use the corrected survey design. '
 'All M2 update slopes were positive; descriptive AUROC was unchanged at the reported precision. Full coefficients, AUROC and absolute Brier scores are retained in the source data. Strictly increasing transformations preserve rank with consistent tie handling; separate empirical Top-20% contrasts are not shown.')

def require(ok,msg):
    if not bool(ok): raise ValueError(msg)
def sha(path):
    h=hashlib.sha256()
    with open(path,'rb') as f:
        for b in iter(lambda:f.read(1024*1024),b''):h.update(b)
    return h.hexdigest()
def columns(d,cols):
    require(set(cols)<=set(d.columns),f'Missing columns: {sorted(set(cols)-set(d.columns))}; actual: {list(d.columns)}')
def numeric(d,cols):
    for c in cols:d[c]=pd.to_numeric(d[c],errors='raise')
    require(np.isfinite(d[cols].to_numpy()).all(),f'Non-finite values: {cols}')
def exact(d,keys,expected):
    require(len(d)==len(expected) and set(d[keys].itertuples(index=False,name=None))==set(expected),f'Unexpected/duplicate/missing keys: {keys}')
def close(a,b,msg):require(np.allclose(a,b,rtol=0,atol=TOL),msg)
def validate(frames):
    d=frames['decomposition'].copy(); c=frames['cells'].copy(); p=frames['parameters'].copy(); v=frames['validation'].copy(); u=frames['corrected_us'].copy(); n=frames['native'].copy()
    keys=['target','role','algorithm','information_set']; components=['brier','uncertainty','grouped_reliability','grouped_resolution','within_bin_residual']
    columns(d,keys+components); numeric(d,components); exact(d,keys,list(product(ALL_TARGETS,['local','cross'],ALGS,LEVELS)))
    close(d.brier,d.uncertainty-d.grouped_resolution+d.grouped_reliability+d.within_bin_residual,'Brier decomposition identity fails')
    require((d[['uncertainty','grouped_reliability','grouped_resolution']]>=0).all().all(),'Negative UNC/REL/RES')
    columns(c,keys+['metric','estimate']); c=c[c.metric.eq('brier')].copy();numeric(c,['estimate']);exact(c,keys,list(product(ALL_TARGETS,['local','cross'],ALGS,LEVELS)))
    dc=d.merge(c[keys+['estimate']],on=keys,validate='one_to_one');close(dc.brier,dc.estimate,'Decomposition differs from approved Brier cell estimates')
    a=dc.loc[dc.target.eq('US2021_2023')&dc.role.eq('cross')&dc.algorithm.eq('M29')].set_index('information_set').loc[LEVELS].reset_index()
    require(a.loc[1,'brier']>a.loc[0,'brier'] and a.loc[1,'grouped_reliability']>a.loc[0,'grouped_reliability'] and a.loc[1,'grouped_resolution']<a.loc[0,'grouped_resolution'],'Representative I3-to-I5 pattern changed')
    rk=['target','information_set','method']; columns(v,rk+['n','brier','AUROC_descriptive']);numeric(v,['n','brier','AUROC_descriptive']);exact(v,rk,list(product(TARGETS,STRATEGIES,METHODS)))
    require(v.n.eq(v.target.map({'KR2024':4369,'US2021_2023':4572})).all(),'Stage33 target sample size mismatch')
    require(v.brier.between(0,1).all() and v.AUROC_descriptive.between(0,1).all(),'Invalid recalibration score')
    columns(p,rk+['alpha','beta','direction','update_period']); numeric(p,['alpha','beta']);exact(p,rk,list(product(TARGETS,STRATEGIES,['M1','M2'])))
    require(p.direction.eq(p.target.map({'KR2024':'US_to_KR','US2021_2023':'KR_to_US'})).all(),'Update direction mismatch')
    require(p.update_period.eq(p.target.map({'KR2024':'KNHANES_2022_2023','US2021_2023':'NHANES_2015_2016'})).all(),'Wrong update population')
    require(p.beta.gt(0).all() and p.loc[p.method.eq('M1'),'beta'].eq(1).all(),'Non-positive slope or unexpected M1 slope')
    columns(u,['metric','estimate','df','lower95','upper95']);numeric(u,['estimate','df','lower95','upper95']);require(len(u)==18 and not u.metric.duplicated().any() and u.df.eq(15).all(),'Corrected US Stage33 table not the expected 18 rows/df 15')
    require(u.lower95.le(u.estimate).all() and u.upper95.ge(u.estimate).all(),'Invalid corrected design intervals')
    us=u.set_index('metric'); expect={f'b_S{s[1:]}_{m}' for s,m in product(STRATEGIES,METHODS)}|{f'd_S{s[1:]}_{m}_{q}' for s,(m,q) in product(STRATEGIES,[('M1','M0'),('M2','M0'),('M2','M1')])};require(set(us.index)==expect,'Unexpected corrected US metric keys')
    v['brier_stage33_original']=v.brier
    for s in STRATEGIES:
        for m in METHODS:
            mask=v.target.eq('US2021_2023')&v.information_set.eq(s)&v.method.eq(m); k=f'b_S{s[1:]}_{m}'
            close(v.loc[mask,'brier'],us.loc[k,'estimate'],f'Corrected US Brier differs from frozen Stage33: {k}');v.loc[mask,'brier']=us.loc[k,'estimate'];v.loc[mask,'corrected_lower95']=us.loc[k,'lower95'];v.loc[mask,'corrected_upper95']=us.loc[k,'upper95']
        for m,q in [('M1','M0'),('M2','M0'),('M2','M1')]:
            close(us.loc[f'b_S{s[1:]}_{m}','estimate']-us.loc[f'b_S{s[1:]}_{q}','estimate'],us.loc[f'd_S{s[1:]}_{m}_{q}','estimate'],'Corrected US paired difference mismatch')
    columns(n,['target','strategy','n_f4','weighted_brier']);n=n[n.target.isin(TARGETS)].copy();numeric(n,['n_f4','weighted_brier']);n['information_set']=n.strategy.map({'S5_LOCAL':'I5','S7_LOCAL':'I7','S10_LOCAL':'I10'});exact(n,['target','information_set'],list(product(TARGETS,STRATEGIES)))
    require(n.n_f4.eq(n.target.map({'KR2024':4369,'US2021_2023':4572})).all(),'Native F4 sample size mismatch')
    r=[]
    for t,s in product(TARGETS,STRATEGIES):
        z=v[v.target.eq(t)&v.information_set.eq(s)].set_index('method').loc[METHODS];b=z.brier.to_numpy();auc=z.AUROC_descriptive.to_numpy(); beta=float(p.loc[p.target.eq(t)&p.information_set.eq(s)&p.method.eq('M2'),'beta'].iloc[0]);
        require(np.max(np.abs(auc-auc[0]))<1e-10,'Observed AUROC changes under Stage33 recalibration')
        require(b[1]<b[0] and b[2]<b[0],'Expected M1/M2 improvement over M0 changed')
        r.append(dict(target=t,information_set=s,beta_M2=beta,AUROC_M0=auc[0],AUROC_M2=auc[2],delta_AUROC=auc[2]-auc[0],Brier_M0=b[0],Brier_M1=b[1],Brier_M2=b[2],delta_Brier_M2_M0=b[2]-b[0],M2_better_than_M1=bool(b[2]<b[1]),rank_statement='Strictly increasing transform; invariant with consistent ties; not independently measured Top20 contrast'))
    rank=pd.DataFrame(r);require((~rank.M2_better_than_M1).sum()==2,'Expected two cases where M2 does not improve on M1')
    # Preserve the exact plotted transformation alongside the absolute estimates.
    baseline=rank.set_index(['target','information_set']).Brier_M0
    for frame,score in [(v,'brier'),(n,'weighted_brier')]:
        frame['brier_M0_reference']=[float(baseline.loc[(t,s)]) for t,s in zip(frame.target,frame.information_set)]
        frame['brier_reduction_vs_M0_x1000']=1000*(frame.brier_M0_reference-frame[score])
    # Read signed paired contrasts, not differences of marginal confidence limits.
    v['gain_lower95_x1000']=np.nan;v['gain_upper95_x1000']=np.nan;v['gain_df']=np.nan
    v['gain_interval_method']=''
    for target,table,df in [('KR2024',frames['kr_inference'].copy(),165),('US2021_2023',u.copy(),15)]:
        columns(table,['metric','estimate','df','lower95','upper95','method'])
        numeric(table,['estimate','df','lower95','upper95'])
        require(len(table)==18 and set(table.metric)==expect and not table.metric.duplicated().any() and table.df.eq(df).all(),'Invalid Stage33 design inference table: '+target)
        require(table.method.eq('FULL_DESIGN_F4_DOMAIN_CONDITIONAL_ON_UPDATE_PARAMS_T95').all(),'Unexpected design interval method')
        require(table.lower95.le(table.estimate).all() and table.upper95.ge(table.estimate).all(),'Invalid Stage33 design intervals')
        tab=table.set_index('metric')
        for info in STRATEGIES:
            subset=v[v.target.eq(target)&v.information_set.eq(info)].set_index('method')
            for m in METHODS:
                close(subset.loc[m,'brier'],tab.loc[f'b_S{info[1:]}_{m}','estimate'],'Stage33 marginal point mismatch')
            for m,q in [('M1','M0'),('M2','M0'),('M2','M1')]:
                close(subset.loc[m,'brier']-subset.loc[q,'brier'],tab.loc[f'd_S{info[1:]}_{m}_{q}','estimate'],'Stage33 paired point mismatch')
            for m in ['M1','M2']:
                row=tab.loc[f'd_S{info[1:]}_{m}_M0'];mask=v.target.eq(target)&v.information_set.eq(info)&v.method.eq(m)
                close(v.loc[mask,'brier_reduction_vs_M0_x1000'],-1000*row.estimate,'Signed gain mismatch')
                v.loc[mask,'gain_lower95_x1000']=-1000*row.upper95
                v.loc[mask,'gain_upper95_x1000']=-1000*row.lower95
                v.loc[mask,'gain_df']=df;v.loc[mask,'gain_interval_method']=row.method
    require(v.loc[v.method.ne('M0'),'gain_lower95_x1000'].notna().sum()==12,'Missing paired intervals')
    return a,v,n,rank,p

def load(root):
    frames={}; hashes={}
    for key,(rel,expected) in SOURCES.items():
        path=root/rel;require(path.is_file(),f'Missing frozen source: {path}');h=sha(path);require(h==expected,f'Hash mismatch: {rel}; expected {expected}; actual {h}');frames[key]=pd.read_csv(path);hashes[str(rel)]=h
    result=validate(frames);return result,hashes

def clean(ax):
    for side in ('top','right'):ax.spines[side].set_visible(False)
    for side in ('left','bottom'):ax.spines[side].set_color(GREY);ax.spines[side].set_linewidth(.65)
    ax.tick_params(length=3,width=.6,color=GREY,labelsize=8,pad=3)
    ax.grid(axis='y',color='#ECEEF2',lw=.5);ax.set_axisbelow(True)
def draw(a,v,n,rank,p,folder,preview=False):
    import sys
    for path in [Path('/System/Library/Fonts/Supplemental/Arial.ttf'),Path('/System/Library/Fonts/Supplemental/Arial Bold.ttf'),Path('/Library/Fonts/Arial.ttf'),Path('/Library/Fonts/Arial Bold.ttf'),Path.home()/'Library/Fonts/Arial.ttf']:
        if path.is_file():font_manager.fontManager.addfont(str(path))
    available={f.name for f in font_manager.fontManager.ttflist}
    if sys.platform=='darwin' and 'Arial' not in available:
        raise ValueError('Arial not found. Enable Arial in macOS Font Book, then rerun.')
    font=next((x for x in ['Arial','Arimo','Liberation Sans','DejaVu Sans'] if x in available),'DejaVu Sans')
    ink='#262B33'; grey='#8993A1'; grid='#E7EBEF'
    plt.rcParams.update({'font.family':font,'font.size':8,'text.color':ink,'axes.labelcolor':ink,'xtick.color':ink,'ytick.color':ink,'pdf.fonttype':42,'ps.fonttype':42,'svg.fonttype':'none','savefig.facecolor':'white','axes.linewidth':.65})
    fig=plt.figure(figsize=(180/25.4,100/25.4),facecolor='white')
    def style(ax):
        for side in ['top','right','left']:ax.spines[side].set_visible(False)
        ax.spines['bottom'].set_color(grey);ax.spines['bottom'].set_linewidth(.65)
        ax.tick_params(axis='x',labelsize=8,length=3,width=.65,pad=3,color=grey)
        ax.tick_params(axis='y',labelsize=8,length=0,pad=5)
        ax.grid(axis='x',color=grid,lw=.5);ax.set_axisbelow(True)
        ax.axvline(0,color='#697582',lw=.8,zorder=2)
    def lollipop(ax,x,y,col,emph=False,native=False,signed=False):
        ax.hlines(y,0,x,color=col,lw=1.65 if emph else 1.0,linestyles='--' if native else '-',zorder=3)
        ax.plot(x,y,'o',ms=4.7 if emph else 3.8,mfc='white' if native else col,mec=col,mew=.95,zorder=4)
        label=f'{x:+.2f}' if signed else f'{x:.2f}'
        ax.annotate(label,(x,y),xytext=(5 if x>=0 else -5,0),textcoords='offset points',ha='left' if x>=0 else 'right',va='center',fontsize=7.1,fontweight='bold' if emph else 'normal',color=ink,zorder=5)
    def key(col,label,emph=False,native=False):
        return Line2D([0],[0],color=col,lw=1.25,marker='o',markersize=4.4 if emph else 3.8,markerfacecolor='white' if native else col,markeredgecolor=col,linestyle='--' if native else '-',label=label)
    fig.text(.018,.956,'A',fontsize=11,fontweight='bold',va='center')
    fig.text(.51,.956,'B',fontsize=11,fontweight='bold',va='center')
    bx=fig.add_axes([.105,.25,.365,.66]);style(bx)
    vals=a.brier.to_numpy(float);unc=a.uncertainty.to_numpy(float)
    close(unc,np.repeat(unc[0],5),'Uncertainty is not invariant')
    specs=[('Reliability (calibration error)',np.diff(a.grouped_reliability.to_numpy(float))*1000,'#C58B9C'),('Negative resolution',-np.diff(a.grouped_resolution.to_numpy(float))*1000,'#7396BC'),('Within-bin residual',np.diff(a.within_bin_residual.to_numpy(float))*1000,'#A997C4')]
    delta=np.diff(vals)*1000;close(delta,sum(z[1] for z in specs),'Adjacent component changes do not sum to observed change')
    specs.append(('Total Brier change',delta,'#354F59'))
    xx=np.arange(4)*1.28
    for i,y in enumerate(xx):
        if i%2==0:bx.axhspan(y-.55,y+.55,color='#F8F9FA',zorder=0)
        for j,(lab,vs,col) in enumerate(specs):lollipop(bx,float(vs[i]),y+[-.39,-.13,.13,.39][j],col,emph=j==3,signed=True)
    bx.set_yticks(xx,['I3 → I5','I5 → I7','I7 → I9','I9 → I10']);bx.set_ylim(xx[-1]+.65,-.65)
    extreme=max(10.,max(np.max(np.abs(s[1])) for s in specs));limit=max(12.5,extreme+2.8)
    bx.set_xlim(-limit,limit);bx.xaxis.set_major_locator(MultipleLocator(5))
    bx.set_xlabel('Brier score change (×1,000)',fontsize=8.1,labelpad=5)
    bx.legend(handles=[key(col,lab,emph=j==3) for j,(lab,_,col) in enumerate(specs)],loc='upper center',bbox_to_anchor=(.5,-.17),ncol=2,frameon=False,fontsize=6.8,handlelength=1.3,handletextpad=.4,columnspacing=.65,labelspacing=.6)
    ax=fig.add_axes([.625,.25,.34,.66]);style(ax)
    methods=[('M1','#7396BC',-.26),('M2','#A997C4',0),('Native','#68737D',.26)]
    positions=[0,1.05,2.10,4.00,5.05,6.10];extent=[0.]
    for i,(y,(t,s)) in enumerate(zip(positions,product(TARGETS,STRATEGIES))):
        if i%2==0:ax.axhspan(y-.46,y+.46,color='#F8F9FA',zorder=0)
        z=v[v.target.eq(t)&v.information_set.eq(s)].set_index('method')
        ref=float(n.loc[n.target.eq(t)&n.information_set.eq(s),'brier_reduction_vs_M0_x1000'].iloc[0])
        for m,col,offset in methods:
            if m=='Native':x=ref
            else:
                row=z.loc[m];x=float(row.brier_reduction_vs_M0_x1000)
                require(float(row.gain_lower95_x1000)<=x<=float(row.gain_upper95_x1000),'Invalid paired confidence interval')
            extent.append(x);lollipop(ax,x,y+offset,col,native=m=='Native')
    ax.axhline(2.75,color='#DCE1E7',lw=.65,ls=(0,(3,3)))
    ax.set_yticks(positions,['S5','S7','S10']*2);ax.set_ylim(6.60,-1.05)
    for yy, label in [(-.71,'US → KR'),(3.26,'KR → US')]:
        ax.text(-.025,yy,label,transform=ax.get_yaxis_transform(),ha='right',va='center',fontsize=7.8,fontweight='bold',clip_on=False)
    high=max(extent);low=min(extent)
    ax.set_xlim(min(-.5,low-2),max(23.5,high+3.5));ax.xaxis.set_major_locator(MultipleLocator(5))
    ax.set_xlabel('Brier reduction vs direct transfer (×1,000)',fontsize=8.0,labelpad=5)
    ax.legend(handles=[key('#7396BC','M1: Intercept recalibration'),key('#A997C4','M2: Intercept and slope recalibration'),key('#68737D','Native model benchmark',native=True)],loc='upper center',bbox_to_anchor=(.5,-.17),ncol=1,frameon=False,fontsize=6.8,handlelength=1.55,handletextpad=.5,labelspacing=.4)
    fig.canvas.draw();folder=Path(folder);folder.mkdir(parents=True,exist_ok=True)
    if preview:fig.savefig(folder/'Figure_05_Layout.png',dpi=240)
    else:
        for ext in ['pdf','svg','png','tiff']:
            kw={'dpi':600} if ext in ['png','tiff'] else {}
            if ext=='tiff':kw['pil_kwargs']={'compression':'tiff_lzw'}
            fig.savefig(folder/f'{NAME}.{ext}',**kw)
        for ext in ['png','tiff']:
            with Image.open(folder/f'{NAME}.{ext}') as im:require(im.width>=4250 and im.height>=2362 and all(abs(k-600)<1 for k in im.info.get('dpi',(0,0))),'Raster output resolution invalid');im.verify()
    plt.close(fig);return font
def publish(root,mapping):
    # Transaction-like publish: backup existing named destinations and roll back on error.
    with tempfile.TemporaryDirectory(prefix='.figure05_commit_',dir=root/BASE) as tmp:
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
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--root',type=Path,default=Path.cwd());parser.add_argument('--check',action='store_true');parser.add_argument('--replace',action='store_true');parser.add_argument('--install',action='store_true');args=parser.parse_args();root=args.root.resolve()
    result,hashes=load(root); a,v,n,rank,p=result
    print('[PASS] 120 Brier decompositions agree with approved cells; all 18 recalibration estimates and 12 parameter records checked; corrected US Brier agrees; six M2 slopes positive; AUROC unchanged; two M2 cases worse than M1; all 12 paired gain intervals checked.')
    for k,h in hashes.items():print('[SOURCE]',k,h)
    if args.check:print('[PASS] Read-only check; no files changed.');return
    require((root/BASE).is_dir() and (root/CODE.parent).is_dir(),'Existing project output or code directory missing')
    files={f'{NAME}.{e}':BASE/'01_Main_Figures'/NAME/f'{NAME}.{e}' for e in ['pdf','svg','png','tiff']}
    for s in ['Brier_Decomposition','Recalibration','Native_References','Ranking','Update_Parameters']:
        files[f'{NAME}_{s}.csv']=BASE/'05_Figure_Source_Data'/NAME/f'{NAME}_{s}.csv'
    files.update({f'{NAME}_Caption.txt':BASE/'06_Figure_Legends'/f'{NAME}_Caption.txt',f'{NAME}_QC_Report.json':BASE/'07_Figure_Quality_Reports'/f'{NAME}_QC_Report.json',f'{NAME}_Manifest.json':BASE/'08_Figure_Table_Manifest'/f'{NAME}_Manifest.json'})
    require(args.replace or not any((root/f).exists() for f in files.values()),'Existing outputs: use --replace');require(not args.install or args.replace or not (root/CODE).exists(),'Existing script: use --replace --install')
    with tempfile.TemporaryDirectory(prefix='.figure05_render_',dir=root/BASE) as tmp:
        folder=Path(tmp);font=draw(*result,folder)
        for data,s in zip(result,['Brier_Decomposition','Recalibration','Native_References','Ranking','Update_Parameters']):data.to_csv(folder/f'{NAME}_{s}.csv',index=False,float_format='%.17g')
        (folder/f'{NAME}_Caption.txt').write_text(CAPTION+'\n',encoding='utf-8')
        qc={'status':'PASS','source_hashes':hashes,'decomposition_cells_checked':120,'decomposition_cells_plotted':5,'recalibration_estimates':18,'native_references':6,'positive_M2_slopes':6,'unchanged_AUROC':6,'M2_worse_than_M1':2,'font':font,'panels':2,'paired_gain_intervals_validated':12,'paired_gain_intervals_plotted':0,'gain_interval_df':{'KR2024':165,'US2021_2023':15},'panel_A_orientation':'horizontal grouped signed lollipops; three components and observed change','figure_size_mm':[180,100],'panel_b_reference':'M0; positive Brier reduction; paired M1/M2 point-estimate lollipops; 12 nominal design-based 95% CIs retained in source CSV, not plotted; native point-reference dashed lollipops; slopes and AUROC retained in Ranking CSV, not plotted','limitations':'Top20 invariance is conditional mathematical interpretation, not an independent empirical contrast; grouped decomposition and AUROC are descriptive; no coefficient uncertainty propagated; no visual author approval asserted.'}
        (folder/f'{NAME}_QC_Report.json').write_text(json.dumps(qc,indent=2)+'\n',encoding='utf-8')
        script=Path(__file__).resolve();manifest={'figure':NAME,'sources':hashes,'script_sha256':sha(script),'files':[{'path':str(f),'sha256':sha(folder/k)} for k,f in files.items() if not k.endswith('_Manifest.json')]}
        if args.install:manifest['script_path']=str(CODE)
        (folder/f'{NAME}_Manifest.json').write_text(json.dumps(manifest,indent=2)+'\n',encoding='utf-8')
        require(all(sha(root/k)==h for k,h in hashes.items()),'Frozen source changed during render')
        mapping=[(folder/k,root/f) for k,f in files.items()]
        if args.install and script!=(root/CODE).resolve():mapping.append((script,root/CODE))
        publish(root,mapping)
    print('[PASS] Figure 5 published; frozen data unchanged.')
    for f in files.values():print(f)
if __name__=='__main__':
    try:main()
    except (ValueError,OSError,KeyError,TypeError) as e:raise SystemExit('[STOP] '+str(e))
