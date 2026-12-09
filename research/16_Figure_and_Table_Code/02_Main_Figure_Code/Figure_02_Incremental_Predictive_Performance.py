#!/usr/bin/env python3
"""Figure 2. Read approved local Stage39/Stage38 results; never fit or simulate data.
Use --check for a read-only audit, --replace --install to publish and install.
"""
import argparse, csv, hashlib, json, math, os, shutil, tempfile
from pathlib import Path
import pandas as pd
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib import font_manager
from matplotlib.ticker import MultipleLocator, FuncFormatter
from PIL import Image
from scipy.stats import t as student_t

NAME = 'Figure_02'
DISPLAY_SCALE = 1000.0
BASE = Path('09_Final_Figures_and_Tables')
STAT = Path('07_Statistical_Results/Stage39/Current')
APP = STAT/'Approved/Stage38_Independent_Replication.csv'
KEY = STAT/'Reporting/Stage39_Key_Results.csv'
LOCAL = STAT/'Reporting/Stage39_Local_Strategy_Performance.csv'
CODE = Path('16_Figure_and_Table_Code/02_Main_Figure_Code')/'Figure_02_Incremental_Predictive_Performance.py'
TARGETS = ['KR2024','US2015_2016','US2017_Mar2020','US2021_2023']
LABELS = dict(zip(TARGETS,['Korea 2024','United States 2015–2016','United States 2017–March 2020','United States 2021–2023']))
SIZES = dict(zip(TARGETS,[4369,3993,5887,4572]))
DFS = dict(zip(TARGETS,[165,15,25,15]))
STAGES = dict(zip(TARGETS,[25,26,27,28]))
GROUPS = [('d510','5 vs 10 predictors','S5_LOCAL','S10_LOCAL'),('d57','5 vs 7 predictors','S5_LOCAL','S7_LOCAL'),('d710','7 vs 10 predictors','S7_LOCAL','S10_LOCAL')]
STRATEGIES = ['S5_LOCAL','S7_LOCAL','S10_LOCAL']
PAIRED_METHOD = 'R_SURVEY_TAYLOR_FULL_ORIGINAL_FRAME_F4_DOMAIN'
CELL_METHOD = 'R_SURVEY_TAYLOR_FULL_FRAME_DOMAIN'
CAPTION = ('Figure 2. Incremental predictive performance of independently selected strategies across temporal evaluation populations. '
           'Points and horizontal lines represent paired survey-weighted Brier score differences and nominal 95% confidence intervals, respectively, estimated using Taylor linearisation. '
           'The paired difference is the Brier score of the strategy using fewer predictors minus that of the strategy using more predictors. Negative values favour fewer predictors and positive values favour more predictors. Point estimates and confidence limits are multiplied by 1,000 for display; source data retain the original Brier scale. '
           'Filled blue circles indicate the five-versus-ten-predictor comparison (the sole prespecified primary comparison in Korea 2024 and supportive comparisons in the three United States periods). Open mauve and rose circles indicate descriptive five-versus-seven and seven-versus-ten-predictor comparisons, respectively. Marker fill denotes the evidence category, not statistical significance. '
           'All displayed P values are nominal (unadjusted). The Korean key-secondary testing gate was not opened; the S5 vs S7 and S7 vs S10 contrasts are descriptive and their P values do not establish confirmatory significance. '
           'S5, S7 and S10 are independently selected country-specific strategies using five, seven and ten predictors, respectively. All contrasts are within the common F4 evaluation domain.')

def require(ok, msg):
    if not ok: raise ValueError(msg)

def sha(path):
    h=hashlib.sha256()
    with path.open('rb') as f:
        for block in iter(lambda:f.read(1024*1024), b''): h.update(block)
    return h.hexdigest()

def one(df, label, **kwargs):
    selected=df
    for k,v in kwargs.items(): selected=selected[selected[k].eq(v)]
    require(len(selected)==1, f'{label}: expected exactly one record for {kwargs}; got {len(selected)}')
    return selected.iloc[0]

def equal(a,b,label,tol=1e-10):
    require(math.isfinite(float(a)) and math.isfinite(float(b)) and abs(float(a)-float(b))<=tol, f'{label}: {a} != {b}')

def read_checked(root, rel, columns):
    path=root/rel
    require(path.is_file(), f'Missing source: {rel}')
    df=pd.read_csv(path)
    require(set(columns)<=set(df.columns), f'{rel}: missing {sorted(set(columns)-set(df.columns))}')
    return df

def validate_row(r, target, method, paired):
    require(r['method']==method and r['status']=='ESTIMABLE', f'Wrong method/status: {target} {r["metric"]}')
    for c in ['estimate','se','df','lower95','upper95','n_f4']:
        require(math.isfinite(float(r[c])), f'Nonfinite {c}: {target} {r["metric"]}')
    require(r['lower95']<=r['estimate']<=r['upper95'] and r['se']>0, 'Invalid confidence interval/SE')
    equal(r['df'],DFS[target],target+' df'); equal(r['n_f4'],SIZES[target],target+' n_f4')
    if paired:
        require(pd.notna(r['p_value']) and 0<=r['p_value']<=1, 'Invalid paired P value')
        audit_nominal(r, target)
    else: require(0<=r['estimate']<=1, 'Invalid Brier score')

def audit_nominal(r, label):
    v, se, df = (float(r[k]) for k in ('estimate','se','df'))
    critical = student_t.ppf(.975, df)
    equal(r['lower95'], v-critical*se, label+' nominal lower95', 1e-9)
    equal(r['upper95'], v+critical*se, label+' nominal upper95', 1e-9)
    equal(r['p_value'], 2*student_t.sf(abs(v/se),df), label+' nominal P', 1e-8)
    require((r['p_value']<.05)==(r['lower95']>0 or r['upper95']<0), label+' nominal CI/P mismatch')

def load(root):
    hashes={str(p):sha(root/p) for p in [APP,KEY,LOCAL]}
    approved=read_checked(root,APP,['target','family','strategy','metric','estimate','se','df','lower95','upper95','p_value','method','status','n_f4'])
    keys=read_checked(root,KEY,['target','strategy','metric','estimate','lower95','upper95','p_value_nominal','n_f4','method','evidence_layer','interpretation','source_relative_path','source_row_key','source_sha256'])
    local=read_checked(root,LOCAL,['target','strategy','n_f4','weighted_brier','brier_lower95','brier_upper95','stage38_csv','stage38_sha256'])
    require(len(keys)==6 and len(local)==12, 'Unexpected reporting table row count')
    for frame, pathcol, hashcol in [(keys,'source_relative_path','source_sha256'),(local,'stage38_csv','stage38_sha256')]:
        require(frame[pathcol].eq(str(APP)).all(), 'Reporting source path mismatch')
        require(frame[hashcol].eq(hashes[str(APP)]).all(), 'Reporting source SHA256 mismatch; investigate release consistency')
    rows=[]; cells={}; pair={}
    for t in TARGETS:
        for s in STRATEGIES:
            r=one(approved,'Brier component',target=t,family='LOCAL_FOREIGN_BRIER_TAYLOR',strategy=s,metric='brier')
            validate_row(r,t,CELL_METHOD,False)
            q=one(local,'Stage39 local',target=t,strategy=s)
            for a,b in [('estimate','weighted_brier'),('lower95','brier_lower95'),('upper95','brier_upper95'),('n_f4','n_f4')]: equal(r[a],q[b],f'{t}/{s}/{a}')
            cells[t,s]=r
            rows.append(dict(r.to_dict(),source_relative_path=str(APP),source_sha256=hashes[str(APP)],plotted=False,evidence_status='component_Brier',p_displayed=False))
        family=f'PAIRED_TAYLOR_STAGE{STAGES[t]}_LINEAR'; strategy=f'stage{STAGES[t]}_linear'
        for m,title,a,b in GROUPS:
            r=one(approved,'Paired Taylor',target=t,family=family,strategy=strategy,metric=m)
            validate_row(r,t,PAIRED_METHOD,True)
            equal(r['estimate'],cells[t,a]['estimate']-cells[t,b]['estimate'],f'{t}/{m} paired identity')
            status='primary' if t=='KR2024' and m=='d510' else 'supportive' if m=='d510' else 'gate_closed_descriptive' if t=='KR2024' else 'descriptive'
            if t=='KR2024' or m=='d510':
                q=one(keys,'Stage39 key',target=t,strategy=strategy,metric=m)
                expected={'primary':('A_CONFIRMATORY','PRIMARY_NOT_SIGNIFICANT'),'supportive':('C_SUPPORT','SUPPORT_ONLY_NOT_CONFIRMATORY'),'gate_closed_descriptive':('B_GATE_CLOSED','NOMINAL_ONLY_GATE_CLOSED')}[status]
                require((q['evidence_layer'],q['interpretation'])==expected, f'{t}/{m}: evidence status mismatch')
                require(q['method']==PAIRED_METHOD and q['source_row_key']==f'target={t};family={family};metric={m}', f'{t}/{m}: source key mismatch')
                for x,y in [('estimate','estimate'),('lower95','lower95'),('upper95','upper95'),('p_value','p_value_nominal'),('n_f4','n_f4')]: equal(r[x],q[y],f'{t}/{m}/{x}')
            if status=='primary': require(r['p_value']>=.05,'Primary gate status changed; review manuscript before plotting')
            item=dict(r.to_dict(),source_relative_path=str(APP),source_sha256=hashes[str(APP)],plotted=True,evidence_status=status,p_displayed=True)
            pair[t,m]=item; rows.append(item)
    require(len(pair)==12 and len(rows)==24,'Unexpected record count')
    require(all(sha(root/p)==h for p,h in hashes.items()),'Source changed during read')
    return pair,rows,hashes

def draw(pair, folder):
    available={f.name for f in font_manager.fontManager.ttflist}
    font=next((x for x in ['Arial','Helvetica','Liberation Sans','DejaVu Sans'] if x in available),'DejaVu Sans')
    plt.rcParams.update({'font.family':font,'font.size':9,'pdf.fonttype':42,'svg.fonttype':'none','axes.unicode_minus':True,'savefig.facecolor':'white'})
    # Colour distinguishes contrast groups; filled/open markers distinguish evidence classes.
    dark='#303439'; muted='#626A72'
    palette=[('#6286C9','#EDF2FC','#405F9A'),('#9380BF','#F2EFF9','#6D579A'),('#CC83A1','#FCF0F5','#9B5373')]
    fig=plt.figure(figsize=(7.45,5.45),facecolor='white')
    gs=fig.add_gridspec(1,5,width_ratios=[1.90,2.18,1.75,.69,.84],left=.035,right=.975,top=.927,bottom=.125,wspace=.035)
    la,ax,ra,pa,ea=[fig.add_subplot(gs[0,i]) for i in range(5)]
    for a in (la,ax,ra,pa,ea):
        a.set_ylim(15,-1.55); a.set_yticks([])
        for sp in a.spines.values(): sp.set_visible(False)
    for a in (la,ra,pa,ea): a.set_xlim(0,1); a.set_axis_off()
    bound=max(6,math.ceil(max(abs(r[k])*DISPLAY_SCALE for r in pair.values() for k in ('lower95','upper95'))/2)*2)
    ax.set_xlim(-bound,bound)
    # All three contrast groups share the same white plotting background.
    ax.axvline(0,color='#A1A6AC',lw=.75,ls=(0,(3,3)),zorder=2)
    ax.xaxis.set_major_locator(MultipleLocator(2 if bound<=8 else bound/4))
    ax.xaxis.set_major_formatter(FuncFormatter(lambda x,pos:'0' if abs(x)<1e-10 else f'{x:g}'.replace('-','−')))
    ax.tick_params(axis='x',labelsize=8,length=3,color='#7B858C',pad=4)
    ax.spines['bottom'].set_visible(True); ax.spines['bottom'].set_color('#66727C'); ax.spines['bottom'].set_linewidth(.75)
    ax.set_xlabel('Paired Brier difference (×1,000)',fontsize=9,labelpad=5,color=dark)
    header_y=-.93
    pop_header=la.text(.025,header_y,'Evaluation population',weight='bold',color=dark,va='center',fontsize=8.3)
    difference_header=ra.text(.5,header_y,'Difference\n(95% confidence interval; ×1,000)',ha='center',weight='bold',color=dark,va='center',fontsize=7.6,linespacing=1.15)
    p_header=pa.text(.96,header_y,'Nominal\nP value',weight='bold',ha='right',va='center',color=dark,fontsize=8.0,linespacing=1.15)
    evidence_header=ea.text(.5,header_y,'Evidence',weight='bold',ha='center',va='center',color=dark,fontsize=8.0)
    fmt=lambda x:('0.00' if abs(x)<.005 else f'{x:.2f}'.replace('-','−'))
    numeric_rows=[]
    # A single uninterrupted header ribbon per group, across all three columns.
    from matplotlib.patches import Rectangle
    x0=la.get_position().x0; x1=ea.get_position().x1
    for j,(m,title,_,__) in enumerate(GROUPS):
        base=j*5
        color,bg,heading=palette[j]
        # Use figure coordinates to eliminate the segmented grey header bars.
        y0=fig.transFigure.inverted().transform(ax.transData.transform((0,base+.33)))[1]
        y1=fig.transFigure.inverted().transform(ax.transData.transform((0,base-.33)))[1]
        fig.add_artist(Rectangle((x0,y0),x1-x0,y1-y0,transform=fig.transFigure,facecolor=bg,edgecolor='none',zorder=-1))
        fig.add_artist(Rectangle((x0,y0),.0032,y1-y0,transform=fig.transFigure,facecolor=color,edgecolor='none',zorder=-.8))
        for aa in (la,ax,ra,pa,ea): aa.patch.set_alpha(0)
        la.text(.04,base,title,weight='bold',va='center',color=heading,fontsize=9.0)
        if j>0: ea.text(.5,base,'Descriptive',ha='center',va='center',fontsize=7.6,color=heading)
        for i,t in enumerate(TARGETS):
            r=pair[t,m]; y=base+i+1
            primary=(j==0 and i==0)
            la.text(.025,y,LABELS[t],va='center',fontsize=8.1,color=dark,weight='bold' if primary else 'normal')
            v,l,h=(float(r[k])*DISPLAY_SCALE for k in ('estimate','lower95','upper95'))
            ax.errorbar(v,y,xerr=[[v-l],[h-v]],fmt='o',ms=4.7,mfc=color if j==0 else 'white',mec=color,mew=1.05,ecolor=color,elinewidth=1.15,capsize=2.0,zorder=3)
            # Fixed right anchors for each number give decimal alignment without changing Arial.
            cells=[]
            for xx,txt,align in [(.27,fmt(v),'right'),(.63,f'({fmt(l)},','right'),(.94,f'{fmt(h)})','right')]:
                cells.append(ra.text(xx,y,txt,ha=align,va='center',fontsize=7.9,color=dark))
            numeric_rows.append(cells)
            if j==0:
                ea.text(.5,y,'Focal' if primary else 'Supportive',ha='center',va='center',fontsize=7.6,color=heading if primary else muted,weight='bold' if primary else 'normal')
            p=r['p_value']; pstr='<0.001' if p<.001 else f'{p:.3f}'
            pa.text(.96,y,pstr,ha='right',va='center',color=dark,fontsize=8.1)
    bb=ax.get_position()
    left_direction=fig.text(bb.x0+bb.width*.46,.958,'Favours fewer predictors',ha='right',fontsize=8,color=muted)
    right_direction=fig.text(bb.x0+bb.width*.54,.958,'Favours more predictors',ha='left',fontsize=8,color=muted)
    # Explanation of evidence classes lives in the caption.
    # No figure title, panel letter, decorative banner, or release label.
    fig.canvas.draw()
    renderer=fig.canvas.get_renderer()
    gap=2*fig.dpi/72
    for first,second in [(difference_header,p_header),(p_header,evidence_header),(left_direction,right_direction)]:
        require(second.get_window_extent(renderer).x0-first.get_window_extent(renderer).x1>=gap, 'Column/direction headings overlap; check font metrics')
    for cells in numeric_rows:
        for first,second in zip(cells,cells[1:]):
            require(second.get_window_extent(renderer).x0-first.get_window_extent(renderer).x1>=-.25*fig.dpi/72, 'Numeric columns overlap; check font metrics')
    for ext in ('svg','pdf','png','tiff'):
        kw={'dpi':600} if ext in ('png','tiff') else {}
        if ext=='tiff': kw['pil_kwargs']={'compression':'tiff_lzw'}
        fig.savefig(folder/f'{NAME}.{ext}',**kw)
    plt.close(fig)
    for ext in ('png','tiff'):
        with Image.open(folder/f'{NAME}.{ext}') as im:
            require(im.width>=4400 and im.height>=3200,'Unexpected raster dimensions')
            require(all(abs(x-600)<1 for x in im.info.get('dpi',(0,0))),'Unexpected raster DPI')
            im.verify()
    return font

def publish(root, folder, mapping, obsolete):
    # Prepare all files and backups on same filesystem; restore if commit raises.
    with tempfile.TemporaryDirectory(prefix='.figure02_commit_',dir=root/BASE) as tx:
        work=Path(tx); backups={}; changed=[]; prepared={}
        for i,(src,dest) in enumerate(mapping):
            dest.parent.mkdir(parents=True,exist_ok=True)
            tmp=work/f'new_{i}'; shutil.copy2(src,tmp); prepared[dest]=tmp
        for i,dest in enumerate(list(prepared)+obsolete):
            if dest.exists():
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
    pair,rows,hashes=load(root)
    print('[PASS] 12 paired Taylor contrasts, 12 component Brier estimates, six Stage39 key rows; source hashes agree.')
    for m,*_ in GROUPS:
        for t in TARGETS:
            r=pair[t,m]; print(f'{t:16} {m:5} {r["estimate"]:+.9f} [{r["lower95"]:+.9f}, {r["upper95"]:+.9f}] P={r["p_value"]:.6g} {r["evidence_status"]}')
    if args.check: print('[PASS] Read-only audit; no output changed.'); return
    require((root/BASE).is_dir() and (root/CODE.parent).is_dir(),'Expected project output/code directories missing')
    output={f'{NAME}.{e}':BASE/'01_Main_Figures'/NAME/f'{NAME}.{e}' for e in ('svg','pdf','png','tiff')}
    output.update({f'{NAME}_Source_Data.csv':BASE/'05_Figure_Source_Data'/NAME/f'{NAME}_Source_Data.csv',f'{NAME}_Caption.txt':BASE/'06_Figure_Legends'/f'{NAME}_Caption.txt',f'{NAME}_QC_Report.json':BASE/'07_Figure_Quality_Reports'/f'{NAME}_QC_Report.json',f'{NAME}_Manifest.json':BASE/'08_Figure_Table_Manifest'/f'{NAME}_Manifest.json'})
    obsolete=root/BASE/'05_Figure_Source_Data'/NAME/f'{NAME}_Input.csv'
    require(args.replace or not any((root/p).exists() for p in output.values()),'Existing Figure 2 outputs; use --replace to overwrite')
    require(not args.install or args.replace or not (root/CODE).exists(),'Existing script; use --replace --install')
    with tempfile.TemporaryDirectory(prefix='.figure02_render_',dir=root/BASE) as tmp:
        folder=Path(tmp); font=draw(pair,folder)
        pd.DataFrame(rows).to_csv(folder/f'{NAME}_Source_Data.csv',index=False,encoding='utf-8',float_format='%.17g')
        (folder/f'{NAME}_Caption.txt').write_text(CAPTION+'\n',encoding='utf-8')
        report={'status':'PASS','checks':['exact approved source keys and methods','12 paired and 12 Brier component rows','reporting hashes and values','paired difference identities','nominal confidence limits and two-sided t P values independently recomputed','nominal confidence interval and P-value agreement','F4 sizes and design df','evidence and gate status','rendered statistical heading separation and fixed numeric column alignment','raster dimensions and DPI'],'sources':hashes,'font':font,'font_fallback':font!='Arial','plotted_contrasts':12,'brier_display_multiplier':DISPLAY_SCALE,'source_data_scale':'original Brier score units','difference_direction':'fewer predictors minus more predictors','displayed_difference_decimal_places':2,'displayed_nominal_p_values':12,'source_rows':24,'primary_rows':1,'supportive_rows':3,'descriptive_rows':8,'limitations':'Reads approved inference, does not refit or independently recompute survey variances. Author visual approval required.'}
        (folder/f'{NAME}_QC_Report.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
        script=Path(__file__).resolve()
        manifest={'figure':NAME,'sources':hashes,'script_sha256':sha(script),'files':[{'path':str(p),'sha256':sha(folder/n)} for n,p in output.items() if not n.endswith('_Manifest.json')]}
        if args.install: manifest['script_path']=str(CODE)
        (folder/f'{NAME}_Manifest.json').write_text(json.dumps(manifest,indent=2)+'\n',encoding='utf-8')
        require(all(sha(root/p)==h for p,h in hashes.items()),'Source changed during rendering; no publish')
        mapping=[(folder/n,root/p) for n,p in output.items()]
        if args.install and script!=(root/CODE).resolve(): mapping.append((script,root/CODE))
        publish(root,folder,mapping,[obsolete] if args.replace else [])
    print('[PASS] Figure 2 published; approved statistical files unchanged. Obsolete Input.csv removed if present and --replace enabled.')
    for p in output.values(): print(p)
    if args.install: print(CODE)
    if font!='Arial': print('[NOTE] Arial unavailable; using '+font)

if __name__=='__main__':
    try: main()
    except (ValueError, OSError, KeyError) as exc: raise SystemExit('[STOP] '+str(exc))
