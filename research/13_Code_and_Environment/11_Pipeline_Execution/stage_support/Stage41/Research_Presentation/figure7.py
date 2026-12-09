"""Figure 7: vector workflow with actual offline UI captures, no new statistical calculations."""
import argparse
from pathlib import Path
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch, FancyArrowPatch
from PIL import Image

TITLE='Figure 7. Research-to-demonstration workflow for information-dependent HbA1c screening.'
CAPTION='(A) The research prototype reuses six country-specific frozen models for concurrent HbA1c ≥5.7% and separates native probability and reference strata, cross-national probability updating, and cohort-level capacity evidence. Native reference strata are available only for local S5 M0. Clinical indications and urgent assessment take precedence independently of model scores. (B) Actual interface capture illustrating a hypothetical Korean-to-US I5 source probability of 0.30, transformed with the frozen Stage 33 M1 (intercept) and M2 (intercept and slope) parameters. (C) Actual interface capture displaying the historical survey-weighted Korean 2024 local S5 capacity result at 20% testing capacity (Stage 35; independently replayed in Stage 41F-2b). Capacity is a cohort-level descriptive allocation, with fractional boundary ties, not an individual action threshold. The interface is a research demonstration, not a prospectively validated clinical decision tool. M0, original probability; PPV, positive predictive value; NNS, number needed to screen; NHANES, National Health and Nutrition Examination Survey; KNHANES, Korea National Health and Nutrition Examination Survey.'
METHODS='A local research-demonstration interface was implemented using the frozen country-specific S5, S7 and S10 models. The US models were evaluated using exported coefficients in the browser, and the Korean models through their original Python estimators served via a local same-origin endpoint. Native S5 reference strata, cross-national M1/M2 probability updates and survey-weighted fixed-capacity results were displayed as separate modules. The interface reused the previously frozen coefficients, parameters and aggregate estimates without model refitting or additional statistical inference. Software verification compared interface outputs with the frozen model and historical result assets.'
RESULTS='The implementation presents country-specific predictions, cross-national probability updating and cohort-level capacity evidence in a single research interface (Figure 7). It separates the native S5 reference strata from recalibrated imported-model probabilities and fixed-capacity estimates, allowing the consequences of different information strategies and evaluation objectives to be inspected without treating them as interchangeable. The interface is intended for research demonstration and reproducibility rather than clinical deployment.'
def main():
 p=argparse.ArgumentParser();p.add_argument('--captures',required=True);p.add_argument('--out',required=True);a=p.parse_args();out=Path(a.out);out.mkdir(parents=True,exist_ok=True);cap=Path(a.captures)
 plt.rcParams.update({'font.family':'DejaVu Sans','font.size':8.4,'pdf.fonttype':42,'svg.fonttype':'none','savefig.facecolor':'white'})
 fig=plt.figure(figsize=(7.25,8.45)); ax=fig.add_axes([.055,.63,.89,.34]);ax.set_xlim(0,100);ax.set_ylim(0,100);ax.axis('off');ink='#183947';teal='#176c78';line='#9cb7be';pale='#eaf4f4'
 def box(x,y,w,h,head,body,fill='#f5f8f9',edge='#a7bbc3',fs=8.2):
  ax.add_patch(FancyBboxPatch((x,y),w,h,boxstyle='round,pad=.45,rounding_size=1.4',fc=fill,ec=edge,lw=.8));ax.text(x+w/2,y+h-3.3,head,ha='center',va='top',fontweight='bold',fontsize=9,color=ink);ax.text(x+w/2,y+h-10.2,body,ha='center',va='top',fontsize=fs,color=ink,linespacing=1.25)
 def arrow(x,y,x2,y2):ax.add_patch(FancyArrowPatch((x,y),(x2,y2),arrowstyle='-|>',mutation_scale=9,lw=.9,color=teal))
 ax.text(0,100,'A',fontsize=13,fontweight='bold',color=ink,va='top');ax.text(5,100,'Frozen evidence → research demonstration',fontsize=11,fontweight='bold',color=ink,va='top')
 box(1,67,30,22,'NHANES · US','S5 / S7 / S10\nElastic Net (M03)');box(35,67,30,22,'KNHANES · Korea','S5 / S10: AutoGluon\nS7: FT-Transformer');box(69,67,30,22,'Historical evidence','Transfer & update results\nSurvey-weighted capacity')
 box(1,41,64,17,'Frozen model inference','Hypothetical inputs → native or imported M0',pale,teal,8.2)
 arrow(16,67,16,58);arrow(50,67,50,58)
 box(1,13,30,21,'Native probability','Local S5 M0 reference bands\nS7/S10: probability only');box(35,13,30,21,'Cross-national transfer','Target-specific M1/M2\nProbability scale update');box(69,13,30,21,'Capacity evidence','Historical cohorts, 10–40%\nFractional boundary ties')
 arrow(16,41,16,34);arrow(50,41,50,34);arrow(84,67,84,34)
 ax.text(50,6,'Independent clinical indications and urgent assessment take precedence.',ha='center',va='center',fontsize=8.2,color='#6c4b2d',fontweight='bold');ax.text(50,0,'Research demonstration only · no clinical action threshold or prospective validation',ha='center',va='bottom',fontsize=7.8,color='#536876')
 for label,title,file,rect in [('B','Cross-national probability updating · hypothetical M0','Recalibration_UI.png',[.055,.341,.89,.259]),('C','Fixed-capacity cohort evidence · Korea 2024','Capacity_UI.png',[.055,.045,.89,.263])]:
  aa=fig.add_axes(rect);aa.imshow(Image.open(cap/file));aa.axis('off');fig.text(rect[0],rect[1]+rect[3]+.008,label,fontsize=13,fontweight='bold',color=ink);fig.text(rect[0]+.045,rect[1]+rect[3]+.01,title,fontsize=10,fontweight='bold',color=ink)
 for ext in ['pdf','svg','png']:
  fig.savefig(out/f'Figure_7.{ext}',dpi=600 if ext=='png' else 300,metadata={'Creator':'Stage 41G reproducible figure builder'})
 plt.close(fig);(out/'Figure_7_caption_and_manuscript.txt').write_text(TITLE+'\n\n'+CAPTION+'\n\nMethods — proposed insertion\n'+METHODS+'\n\nResults — proposed insertion\n'+RESULTS+'\n',encoding='utf-8')
if __name__=='__main__':main()
