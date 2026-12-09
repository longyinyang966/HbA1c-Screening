#!/usr/bin/env python3
"""Figure 6: fixed-capacity screening. Direct, hash-verified Stage39 final evidence.
--check is read-only; --replace --install publishes checked figure outputs and installs this script.
"""
import argparse, hashlib, json, os, shutil, tempfile
from pathlib import Path
from itertools import product
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib import font_manager
from matplotlib.patches import Patch
from matplotlib.lines import Line2D
from PIL import Image

NAME='Figure_06'
BASE=Path('09_Final_Figures_and_Tables')
CODE=Path('16_Figure_and_Table_Code/02_Main_Figure_Code/Figure_06_Capacity_Constrained_Screening.py')
EVID=Path('07_Statistical_Results/Stage39/Final_Reporting_Evidence/20261127T130124_011989Z')
PINNED={EVID/'Age_Benchmark/Capacity_Benchmark.csv':'42745f168b786fe09f9cd483f1f57fdb2b016d6591aa32a665025eb0780beac8',Path('07_Statistical_Results/Stage39/Historical_Weight_Reporting_Correction/20261209T091731_490693Z/Stage38H_Corrected.csv'):'4843f04382b299ecde606eb4c7b690b8631328b39834927926a5f8c20de4f43c',Path('07_Statistical_Results/Stage39/Historical_Weight_Reporting_Correction/20261209T091731_490693Z/S7_S10_Corrected.csv'):'e6b76f8595437c3dde687c214ff9ccf10305cbe439a2c2b611c7372795e8550a'}
TARGETS=['KR2024','US2015_2016','US2017_Mar2020','US2021_2023']
LABELS=['Korea\n2024','United States\n2015–2016','United States\n2017–March 2020','United States\n2021–2023']
NS=dict(zip(TARGETS,[4369,3993,5887,4572])); DFS=dict(zip(TARGETS,[165,15,25,15]))
STRATEGIES=['S5','S7','S10','AGE_ONLY']; CAPACITIES=[.1,.2,.3,.4]
COL=dict(zip(STRATEGIES,['#6286C9','#9380BF','#CC83A1','#AAB4C2']))
LAB=dict(zip(STRATEGIES,['5 predictors','7 predictors','10 predictors','Age only']))
DARK='#303439'; GREY='#87919D'; GRID='#E7EAF0'
CAPTION=('Figure 6. Case capture under constrained testing capacity. '
 '(A) Survey-weighted percentage of participants with concurrent HbA1c ≥5.7% captured at testing capacities of 10%, 20%, 30% and 40%, comparing locally developed five-, seven- and ten-predictor selected strategies with age-only prioritisation and the expected case capture under random allocation (diagonal dashed line). The vertical dotted line marks 20% capacity. Rows show the five-, seven- and ten-predictor strategies separately, with the same age-only and random-allocation references repeated within each population. All panels share identical scales; lines connect discrete estimates at the actual testing capacities without marker offsets. '
 '(B) Paired differences in case capture at 20% capacity (percentage points), with nominal 95% confidence intervals, for each evaluation population aligned with panel A. Coloured markers grouped under “Versus age only” show each multivariable strategy minus age-only prioritisation; grey crosses show the seven- minus ten-predictor strategy. Asterisks denote Holm-adjusted P < 0.05 across the family of 12 age comparisons; the four direct strategy comparisons use nominal supportive inference, with all confidence intervals spanning zero. '
 'Direct contrasts use corrected positive-weight United States evaluation frames and a stratified primary-sampling-unit bootstrap with rethresholding. Case capture is the weighted fraction of eligible positive cases selected, not the positive predictive value. The capacity boundary uses fractional selection of tied scores. '
 'All 48 multivariable-versus-age point-estimate gains across four capacities are positive; four of 12 paired differences at 20% capacity remain significant after Holm adjustment. Seven-predictor strategies have higher case-capture point estimates than ten-predictor strategies in all four periods at 20% capacity. Exact P values and estimates are retained in the supplementary data and figure source files. All estimates concern concurrent elevated HbA1c, not incident diabetes.')

def require(c,msg):
    if not bool(c): raise ValueError(msg)
def sha(p):
    h=hashlib.sha256()
    with open(p,'rb') as f:
        for chunk in iter(lambda:f.read(1024*1024),b''): h.update(chunk)
    return h.hexdigest()
def close(a,b,atol=1e-9):return np.allclose(np.asarray(a,dtype=float),np.asarray(b,dtype=float),rtol=0,atol=atol)
def keys(d,cols,expected):
    require(set(cols)<=set(d.columns),'Missing key columns: '+str(cols))
    require(not d.duplicated(cols).any() and set(d[cols].itertuples(index=False,name=None))==expected,'Unexpected or duplicate keys: '+str(cols))
def holm(p):
    p=np.asarray(p,float);o=np.argsort(p);v=np.empty(len(p));v[o]=np.minimum(1,np.maximum.accumulate(p[o]*(len(p)-np.arange(len(p)))));return v

def validate(c,i,s):
    c,i,s=c.copy(),i.copy(),s.copy()
    # Supplementary Data U01, U03 and U04 preserve the original fields used here.
    for df,fields in [(c,['target','strategy','capacity','n_f4','capture','PPV','NNS','cases_per_1000','effective_capacity']), (i,['target','metric','estimate','se','df','lower95','upper95','p_value','n_f4','p_holm']), (s,['target','metric','estimate','se','df','lower95','upper95','p_value','method','status','n_f4'])]:
        require(set(fields)<=set(df.columns),'Missing fields: '+str(set(fields)-set(df.columns)))
        require(df.target.isin(TARGETS).all() and df.n_f4.eq(df.target.map(NS)).all(),'Population/sample mismatch')
    c['capacity']=pd.to_numeric(c.capacity).round(10)
    keys(c,['target','strategy','capacity'],set(product(TARGETS,STRATEGIES,CAPACITIES)))
    require(c[['capture','PPV','NNS','cases_per_1000','effective_capacity']].notna().all().all(),'Missing capacity values')
    require(c.capture.between(0,1).all() and c.PPV.gt(0).all() and c.PPV.le(1).all(),'Invalid capture or PPV')
    require(close(c.effective_capacity,c.capacity) and close(c.NNS,1/c.PPV) and close(c.cases_per_1000,c.capacity*c.PPV*1000),'Capacity/efficiency identity mismatch')
    require((c.sort_values('capacity').groupby(['target','strategy']).capture.diff().dropna()>=-1e-9).all(),'Capture not nondecreasing')
    metrics=STRATEGIES+['S5_MINUS_AGE','S7_MINUS_AGE','S10_MINUS_AGE']
    keys(i,['target','metric'],set(product(TARGETS,metrics)))
    keys(s,['target'],{(t,) for t in TARGETS})
    require(s.metric.eq('CONTRAST__S7_LOCAL_MINUS_S10_LOCAL__top20_capture').all() and s.status.eq('ESTIMABLE').all() and s.method.eq('R_SURVEY_STRATIFIED_PSU_BOOTSTRAP_RETHRESHOLD').all(),'Wrong direct contrast or method')
    for d in (i,s):
        require(d.df.eq(d.target.map(DFS)).all() and d.se.gt(0).all(),'Design degrees of freedom or SE mismatch')
        require(np.isfinite(d[['estimate','lower95','upper95']]).all().all() and (d.lower95<=d.estimate).all() and (d.estimate<=d.upper95).all(),'Invalid interval')
    a=i[i.metric.str.endswith('_MINUS_AGE')].copy(); require(a.p_value.between(0,1).all() and a.p_holm.between(0,1).all(),'Invalid age comparison P values')
    require(close(a.p_holm,holm(a.p_value)), 'Holm adjustment mismatch')
    require(s.p_value.between(0,1).all(),'Invalid direct comparison P values')
    lookup=c.set_index(['target','strategy','capacity']).capture
    for r in i.itertuples():
        want=lookup[r.target,r.metric,.2] if r.metric in STRATEGIES else lookup[r.target,r.metric.split('_MINUS_')[0],.2]-lookup[r.target,'AGE_ONLY',.2]
        require(close(r.estimate,want),'Top20 estimate disagrees with capacity benchmark: '+str((r.target,r.metric)))
    for r in s.itertuples(): require(close(r.estimate,lookup[r.target,'S7',.2]-lookup[r.target,'S10',.2]),'Direct contrast disagrees with benchmark')
    require(a.estimate.gt(0).all() and int((a.p_holm<.05).sum())==4,'Age gain manuscript count mismatch')
    require(s.estimate.gt(0).all() and (s.lower95<0).all() and (s.upper95>0).all() and s.p_value.gt(.05).all(),'Direct contrast manuscript pattern mismatch')
    # All 48 descriptive gains retained, not merely the main capacity.
    ag=c[c.strategy.eq('AGE_ONLY')].set_index(['target','capacity']).capture
    c['gain_over_age_pp']=[100*(r.capture-ag[r.target,r.capacity]) for r in c.itertuples()]
    require(c.loc[c.strategy.ne('AGE_ONLY'),'gain_over_age_pp'].gt(0).all(),'Expected positive descriptive age gains')
    c['displayed_in_panel_A']=True
    i['displayed_in_panel_B']=i.metric.str.endswith('_MINUS_AGE')
    s['displayed_in_panel_B']=True
    return c,i,s


# Historical reporting correction: independent aggregate evidence, not a replacement freeze.
HISTORICAL_EVIDENCE = Path('07_Statistical_Results/Stage39/Historical_Weight_Reporting_Correction/20261209T091731_490693Z')
HISTORICAL_REPORT_SHA = '884d65db9908f96f5f47d6c89f40134276fedccc074d699c3a2b0c99aabf05d7'
def historical_reporting_guard(root):
    p = root / HISTORICAL_EVIDENCE / 'Audit_Report.json'
    a = root / HISTORICAL_EVIDENCE / 'Author_Reporting_Approval.json'
    if not p.is_file() or sha(p) != HISTORICAL_REPORT_SHA:
        raise ValueError('Missing or modified historical audit report')
    d = json.loads(a.read_text(encoding='utf-8'))
    if d.get('decision') != 'APPROVE_REPORTING_CORRECTION' or d.get('audit_report_sha256') != HISTORICAL_REPORT_SHA:
        raise ValueError('Historical reporting correction requires explicit author approval')
    return {str(p.relative_to(root)): HISTORICAL_REPORT_SHA, str(a.relative_to(root)): sha(a)}

def load(root):
    approval_hashes=historical_reporting_guard(root)
    hashes={str(p):sha(root/p) for p in PINNED}
    for p,h in PINNED.items():require(hashes[str(p)]==h,'Source hash differs from pinned reporting evidence: '+str(p))
    return (*validate(*(pd.read_csv(root/p) for p in PINNED)),{**hashes,**approval_hashes})

def pformat(x):return '<0.001' if x<.001 else f'{x:.3f}'
def draw(c,i,s,folder,preview=False):
    font=next((n for n in ['Arial','Liberation Sans','DejaVu Sans'] if any(f.name==n for f in font_manager.fontManager.ttflist)),'DejaVu Sans')
    plt.rcParams.update({'font.family':font,'font.size':7.6,'text.color':DARK,'axes.labelcolor':DARK,'xtick.color':DARK,'ytick.color':DARK,'pdf.fonttype':42,'svg.fonttype':'none','savefig.facecolor':'white','savefig.bbox':None,'legend.frameon':False})
    fig=plt.figure(figsize=(180/25.4,150/25.4),facecolor='white')
    fig.text(.015,.978,'A',weight='bold',fontsize=10.5,va='top')
    fig.text(.015,.300,'B',weight='bold',fontsize=10.5,va='top')
    xs=np.array(CAPACITIES)*100
    markers={'S5':'o','S7':'^','S10':'s','AGE_ONLY':'D'}
    line_styles={'S5':'-','S7':(0,(4,2)),'S10':(0,(1,1.4)),'AGE_ONLY':(0,(4,2,1,2))}
    cc=c.set_index(['target','strategy','capacity']);ii=i.set_index(['target','metric']);ss=s.set_index('target')
    upper=70 if c.capture.max()<=.70 else 80
    lower=-3; high=10
    for j,t in enumerate(TARGETS):
        x=.150+j*.211
        bx=fig.add_axes([x,.105,.184,.178])
        country,period=LABELS[j].split('\n')
        fig.text(x+.092,.978,country,ha='center',va='top',fontsize=7.8,weight='semibold')
        fig.text(x+.092,.951,period,ha='center',va='top',fontsize=7.3)
        axes=[fig.add_axes([x,bottom,.184,.158]) for bottom in (.760,.575,.390)]
        for z in [*axes,bx]:
            for side in ['top','right']:z.spines[side].set_visible(False)
            for side in ['bottom','left']:z.spines[side].set_color(GREY);z.spines[side].set_linewidth(.55)
            z.tick_params(axis='both',length=2.2,width=.55,color=GREY,labelsize=7,pad=2)
            z.grid(axis='y',color='#EDF0F3',lw=.45,zorder=0)
            if j: z.tick_params(axis='y',labelleft=False,length=0);z.spines['left'].set_visible(False)
        for row,(ax,st) in enumerate(zip(axes,STRATEGIES[:3])):
            ax.set(xlim=(8,42),ylim=(0,upper),xticks=[10,20,30,40],yticks=list(range(0,upper+1,20)))
            ax.axvline(20,color='#CCD2D9',lw=.6,ls=':',zorder=1)
            ax.plot(xs,xs,color='#7B8592',lw=.8,ls=(0,(3,3)),zorder=1)
            age=[100*cc.loc[(t,'AGE_ONLY',q),'capture'] for q in CAPACITIES]
            y=[100*cc.loc[(t,st,q),'capture'] for q in CAPACITIES]
            ax.plot(xs,age,color=GREY,lw=1.0,ls=line_styles['AGE_ONLY'],marker='D',mfc='white',mec=GREY,mew=.75,ms=2.9,zorder=3)
            ax.plot(xs,y,color=COL[st],lw=1.35,ls='-',marker=markers[st],mfc='white',mec=COL[st],mew=1.0,ms=3.8,zorder=4)
            if row<2: ax.tick_params(axis='x',labelbottom=False)
            if j==0:
                fig.text(.059,ax.get_position().y0+.079,LAB[st].replace(' ','\n',1),ha='center',va='center',fontsize=7.2,weight='semibold',color=COL[st])
        bx.set(xlim=(-.5,3.5),ylim=(lower,high),xticks=range(4),yticks=[-2,0,2,4,6,8,10])
        bx.set_xticklabels(['5','7','10','7 − 10'],fontsize=7)
        # Shared group header makes the repeated comparisons explicit without twelve repeated age labels.
        bx.plot([-.32,2.32],[-.137,-.137],transform=bx.get_xaxis_transform(),color='#B9C0C9',lw=.55,clip_on=False)
        bx.text(1,-.172,'Versus age only',transform=bx.get_xaxis_transform(),ha='center',va='top',fontsize=6.2,color=DARK)
        bx.axhline(0,color='#687482',lw=.75,ls=(0,(3,3)),zorder=2)
        bx.axvline(2.5,color='#DCE1E7',lw=.55,ls=(0,(2,3)),zorder=1)
        for k,st in enumerate(STRATEGIES):
            r=ii.loc[(t,st+'_MINUS_AGE')] if k<3 else ss.loc[t]
            color=COL[st] if k<3 else '#586578';m=markers[st] if k<3 else 'x'
            v,l,h=100*np.array([r.estimate,r.lower95,r.upper95]);require(l>=lower and h+.9<=high,'Point interval range exceeded')
            bx.errorbar(k,v,yerr=[[v-l],[h-v]],fmt=m,ms=4.0,mfc=color if k<3 else 'none',mec=color,mew=.7 if k<3 else 1.0,ecolor=color,elinewidth=.95,capsize=1.8,capthick=.7,zorder=3)
            if k<3 and r.p_holm<.05: bx.text(k,h+.18,'*',ha='center',va='bottom',fontsize=9,weight='bold',color=DARK)
        if j==0:fig.text(.067,.194,'Case capture difference\nat 20% capacity\n(percentage points)',rotation=90,ha='center',va='center',fontsize=7.6)
    fig.text(.014,.654,'Case capture (%)',rotation=90,ha='center',va='center',fontsize=8)
    fig.text(.558,.338,'Testing capacity (%)',ha='center',va='center',fontsize=7.8)
    handles=[Line2D([],[],color=COL[st] if st!='AGE_ONLY' else GREY,marker=markers[st],ms=3.3,lw=1.15,ls='-' if st!='AGE_ONLY' else line_styles[st],mfc='white',mew=.85,label=LAB[st]) for st in STRATEGIES]
    handles.append(Line2D([],[],color='#737D8A',lw=.85,ls=(0,(3,3)),label='Random allocation'))
    fig.legend(handles=handles,loc='center',bbox_to_anchor=(.558,.035),ncol=5,fontsize=7,handlelength=1.7,handletextpad=.45,columnspacing=1.1)
    fig.text(.558,.011,'* Holm-adjusted P < 0.05;  × seven versus ten predictors (nominal inference).',ha='center',va='center',fontsize=6.6,color=DARK)
    fig.canvas.draw();folder=Path(folder);folder.mkdir(parents=True,exist_ok=True)
    if preview:fig.savefig(folder/'Figure_06_Layout.png',dpi=260)
    else:
        for ext in ('pdf','svg','png','tiff'):
            kw={'dpi':600} if ext in ('png','tiff') else {}
            if ext=='tiff':kw['pil_kwargs']={'compression':'tiff_lzw'}
            fig.savefig(folder/f'{NAME}.{ext}',**kw)
        for ext in ('png','tiff'):
            with Image.open(folder/f'{NAME}.{ext}') as img:
                require(abs(img.width-180/25.4*600)<2 and abs(img.height-150/25.4*600)<2 and all(abs(x-600)<1 for x in img.info.get('dpi',(0,0))),'Raster geometry/DPI mismatch');img.verify()
    plt.close(fig);return font

def publish(root,mapping):
    with tempfile.TemporaryDirectory(prefix='.figure06_commit_',dir=root/BASE) as temp:
        temp=Path(temp);backup={};prepared={};changed=[]
        for k,(src,dest) in enumerate(mapping):
            require(dest.resolve().is_relative_to(root) and not dest.is_symlink(),'Unsafe destination')
            dest.parent.mkdir(parents=True,exist_ok=True);new=temp/f'new_{k}';shutil.copy2(src,new);prepared[dest]=new
            if dest.exists():
                require(dest.is_file(),'Destination not a regular file');old=temp/f'old_{k}';shutil.copy2(dest,old);backup[dest]=old
        try:
            for dest,new in prepared.items():os.replace(new,dest);changed.append(dest)
        except BaseException:
            for dest in reversed(changed):
                if dest in backup:os.replace(backup[dest],dest)
                else:dest.unlink(missing_ok=True)
            raise

def main():
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('--root',type=Path,default=Path.cwd());ap.add_argument('--check',action='store_true');ap.add_argument('--replace',action='store_true');ap.add_argument('--install',action='store_true');args=ap.parse_args();root=args.root.resolve()
    c,i,s,hashes=load(root)
    print('[PASS] 64 capacity estimates; 48 positive descriptive age gains; 28 Top20 inference records; 12 age contrasts (4 Holm-significant); 4 direct contrasts (none nominally significant).')
    for path,h in hashes.items():print('[SOURCE]',path,h)
    if args.check:print('[PASS] Read-only check; no files changed.');return
    require((root/BASE).is_dir() and (root/CODE.parent).is_dir(),'Existing project output or code directory missing')
    files={f'{NAME}.{e}':BASE/'01_Main_Figures'/NAME/f'{NAME}.{e}' for e in ('svg','pdf','png','tiff')}
    for suffix in ('Capacity_Benchmark','Top20_Inference','Seven_vs_Ten_Top20'):
        files[f'{NAME}_{suffix}.csv']=BASE/'05_Figure_Source_Data'/NAME/f'{NAME}_{suffix}.csv'
    files.update({f'{NAME}_Caption.txt':BASE/'06_Figure_Legends'/f'{NAME}_Caption.txt',f'{NAME}_QC_Report.json':BASE/'07_Figure_Quality_Reports'/f'{NAME}_QC_Report.json',f'{NAME}_Manifest.json':BASE/'08_Figure_Table_Manifest'/f'{NAME}_Manifest.json'})
    require(args.replace or not any((root/p).exists() for p in files.values()),'Existing outputs: use --replace');require(not args.install or args.replace or not (root/CODE).exists(),'Existing script: use --replace --install')
    with tempfile.TemporaryDirectory(prefix='.figure06_render_',dir=root/BASE) as temp:
        f=Path(temp);font=draw(c,i,s,f)
        for d,suffix in [(c,'Capacity_Benchmark'),(i,'Top20_Inference'),(s,'Seven_vs_Ten_Top20')]:d.to_csv(f/f'{NAME}_{suffix}.csv',index=False,float_format='%.17g')
        (f/f'{NAME}_Caption.txt').write_text(CAPTION+'\n',encoding='utf-8')
        qc={'status':'PASS','source_hashes':hashes,'capacity_estimates':64,'positive_age_gains':48,'top20_inference_records':28,'age_contrasts':12,'holm_significant_age_contrasts':4,'direct_contrasts':4,'nominal_significant_direct_contrasts':0,'font':font,'figure_mm':[180,150],'panels':2,'displayed_capacities_panel_A':CAPACITIES,'displayed_capacity_panel_B':.2,'panel_A_layout':'3 strategies by 4 evaluation populations; age-only and random references repeated', 'panel_A_marker_offsets_percentage_points':{'S5':0,'S7':0,'S10':0,'AGE_ONLY':0},'panel_A_lines_at_exact_capacities':True, 'panel_A_subplots':12, 'panel_B_subplots':4,'panel_B_direct_contrast_marker':'grey cross','visual_review':'author approval required','limitations':'Supportive analyses; nominal confidence intervals; direct contrasts use bootstrap with rethresholding; no variance re-estimation.'}
        (f/f'{NAME}_QC_Report.json').write_text(json.dumps(qc,indent=2)+'\n',encoding='utf-8')
        script=Path(__file__).resolve();manifest={'figure':NAME,'sources':hashes,'script_sha256':sha(script),'files':[{'path':str(p),'sha256':sha(f/n)} for n,p in files.items() if not n.endswith('_Manifest.json')]}
        if args.install:manifest['script_path']=str(CODE)
        (f/f'{NAME}_Manifest.json').write_text(json.dumps(manifest,indent=2)+'\n',encoding='utf-8')
        require(all(sha(root/p)==h for p,h in hashes.items()),'Frozen source changed during rendering')
        mapping=[(f/n,root/p) for n,p in files.items()]
        if args.install and script!=(root/CODE).resolve():mapping.append((script,root/CODE))
        publish(root,mapping)
    print('[PASS] Figure 6 published. Frozen sources unchanged.')
    for p in files.values():print(p)
    if args.install: print('[INSTALLED]',CODE)
if __name__=='__main__':
    try:main()
    except (ValueError,OSError,KeyError,TypeError) as exc:raise SystemExit('[STOP] '+str(exc))
