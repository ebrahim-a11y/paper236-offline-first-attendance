#!/usr/bin/env python3
"""Recalculate every derivable value in Paper 236 (original=revised numbers except Table XV split)."""
import math
def pct(a,b): return 100*a/b
def wilson(k,n,z=1.959963984540054):
    p=k/n; d=1+z*z/n; c=(p+z*z/(2*n))/d; h=z*math.sqrt(p*(1-p)/n+z*z/(4*n*n))/d
    return 100*max(0,c-h),100*min(1,c+h)
def show(label,val,claimed=""):
    print(f"{label}: {val}   claimed: {claimed}")

print("== Event totals ==")
show("software 6 scenarios x300",6*300,"1800")
show("Android 8 runs x300",8*300,"2400")
show("Table XV deliberate 300+300+300",300*3,"900")
show("Table XV fault 111+124+1",111+124+1,"236")
show("900+236",900+236,"1136")
show("software Table XI correct sum 300*5+294",300*5+294,"1794 implied")
show("software SSR overall 1794/1800 %",pct(1794,1800))
show("scenario F SSR 294/300 %",pct(294,300),"98.0")
show("6 undeliverable /300 %",pct(6,300),"2%")
show("retry recovery 107/113 %",pct(107,113),"94.69")
show("retry excl undeliverable 107/107 %",pct(107,107),"100")
show("113 needing retry /300 %",pct(113,300))
print(" NOTE: 113-6=107 assumes all 6 undeliverable are inside the 113 'required retry' set; text implies but does not tabulate overlap.")
print(" Expected under indep 40% failure on first attempt: 0.4*300=120 events needing >=1 retry; observed 113 plausible, cannot verify seed/process.")
print(" If 6 permanently undeliverable are separate from 40% transient process, denominator definition ambiguous.")

print("\n== Offline availability Table X ==")
for k,n,c in [(300,300,"100.00 CI 98.74-100"),(287,300,"95.67 CI 92.73-97.45")]:
    show(f"{k}/{n} %",pct(k,n),c); show(f" Wilson95 {k}/{n}",tuple(round(x,4) for x in wilson(k,n)),c)
show("13 failures/300 % (5% injected -> expected 15)",pct(13,300),"injected 5%")
print(" 287 successes =13 failures, not 15; consistent with Bernoulli(0.05) draw, not exact 5% quota. Wording '5% injected storage faults' must mean probability.")

print("\n== LFW Table IX ==")
# FP=10/3000 impostor, FN=28/3000 genuine
show("FAR 10/3000 %",pct(10,3000),"0.33")
show("FRR 28/3000 %",pct(28,3000),"0.93")
show("pooled accuracy (6000-38)/6000 %",pct(5962,6000),"99.37 mean-fold")
show("mean-fold implied errors/fold 600*(1-.9937)",600*(1-0.9937))
show("HTER (FAR+FRR)/2 %",(pct(10,3000)+pct(28,3000))/2,"not stated; EER 0.67 claimed")
show("precision genuine TP=2972 FP=10",2972/(2972+10))
show("recall genuine 2972/3000",2972/3000)
p,r=2972/2982,2972/3000; show("F1 genuine",2*p*r/(p+r))
show("specificity 2990/3000",2990/3000)
# t CI: mean 99.37 SD0.41 n10 t9,0.975=2.262
se=0.41/math.sqrt(10); show("t95 halfwidth 2.262*0.41/sqrt10",2.262*se,"CI 99.07-99.66 (halfwidth ~0.29-0.30)")
show("t CI from rounded mean/SD",(99.37-2.262*se,99.37+2.262*se))
show("Wilson pooled 5962/6000",tuple(round(x,3) for x in wilson(5962,6000)),"not claimed; narrower/different estimand")
print(" EER 0.67 pooled / 0.73+-0.39 per fold: CANNOT verify from FP/FN at held-out thresholds; needs all 6000 scores. Plausible: between FAR .33 and FRR .93, near HTER .633.")
print(" Threshold 0.330+-0.007 range .318-.335, score means/SDs: cannot verify without scores.")
print(" Fold-mean 99.37 vs pooled 99.3667: identical here only because equal fold sizes 600; rounding 99.37 OK.")

print("\n== NUAA Table XIII ==")
live_c,live_n,atk_c,atk_n=3076,3362,4979,5761
show("live acc 3076/3362 %",pct(live_c,live_n),"91.49")
show("BPCER 286/3362 %",pct(live_n-live_c,live_n),"8.51")
show("attack acc 4979/5761 %",pct(atk_c,atk_n),"86.43")
show("APCER 782/5761 %",pct(atk_n-atk_c,atk_n),"13.57")
show("overall (3076+4979)/9123 %",pct(live_c+atk_c,live_n+atk_n),"88.29 (abstract 88.3)")
show("Wilson overall 8055/9123",tuple(round(x,4) for x in wilson(8055,9123)),"87.62-88.94")
show("ACER (APCER+BPCER)/2 exact",(pct(782,5761)+pct(286,3362))/2,"11.04")
show("ACER from rounded (13.57+8.51)/2",(13.57+8.51)/2,"11.04")
show("HTER if live=positive FAR=APCER? FRR=BPCER -> same",(pct(782,5761)+pct(286,3362))/2)
# confusion: define live positive: TP=3076 FN=286 FP=782 TN=4979
TP,FN,FP,TN=3076,286,782,4979
prec=TP/(TP+FP); rec=TP/(TP+FN)
show("precision live-positive",prec); show("recall live-positive",rec); show("F1 live",2*prec*rec/(prec+rec))
prec2=TN/(TN+FN); rec2=TN/(TN+FP)
show("precision attack-positive",prec2); show("recall attack-positive (=ADR)",rec2); show("F1 attack",2*prec2*rec2/(prec2+rec2))
show("balanced acc (91.49+86.43)/2 exact",(pct(TP,TP+FN)+pct(TN,TN+FP))/2,"=100-ACER")
show("train+test 3491+9123",3491+9123,"12614 Table II")
show("live total implied? test live 3362; Table II live 5105 => train live",5105-3362)
show("spoof train implied 7509-5761; train sum",(7509-5761,(5105-3362)+(7509-5761)),"1748; 3491")
print(" EER 11.54%: CANNOT verify from one operating point; needs SVM scores/threshold sweep. Note EER>ACER(11.04) is possible if operating point not at crossing? At crossing FAR=FRR=EER, HTER=EER; minimum HTER <=11.04, so EER 11.54 > min HTER is possible only because FAR/FRR curves... check: HTER(t) minimized near crossing; EER approx min HTER, should be <=~11.04+discreteness. 11.54 is 0.50pp above operating HTER - FLAG: inconsistent/suspicious unless EER defined on different scores/subset/interpolation.")
print(" Also no precision/recall/F1 reported for NUAA in text despite Table VII defining them; values above are derivable.")

print("\n== Tables II-VI published/derived ==")
show("CelebA-Spoof 202599+422938",202599+422938,"625537")
show("NUAA 5105+7509",5105+7509,"12614")
for name,acc,claimed in [("DeepFace",97.35,159.0),("SphereFace",99.42,34.8),("FaceNet",99.63,22.2),("CosFace",99.73,16.2),("ArcFace",99.83,10.2),("MobileFaceNet",99.55,27.0)]:
    show(f"Table III {name} 6000*(1-{acc}%)",6000*(1-acc/100),claimed)
show("MobileFaceNet vs ArcFace error ratio 0.45/0.17",0.45/0.17,"orig text 2.6x")
show("size ratio 250/4",250/4,"62.5x orig")
for name,t,claimed in [("MobileNetV2",0.30,200.0),("MobileFaceNet",0.27,222.2),("FaceNet",0.43,139.5)]:
    show(f"Table IV {name} 60/{t}",60/t,claimed)
for name,ap,bp,claimed in [("AuxSup",1.6,1.6,1.6),("DeepPixBiS",0.8,0.0,0.4),("CDCN",0.4,1.7,1.0),("CDCN++",0.4,0.0,0.2)]:
    show(f"Table V {name} ACER ({ap}+{bp})/2",(ap+bp)/2,claimed)
print(" Table V MobileNetV2 rows: acc 92.02/76.05 with HTER 0.41/0.13 and EER-as-|FAR-FRR| 0.69/0.27: arithmetically implausible together if same threshold/dataset:")
for acc,hter,diff in [(92.02,0.41,0.69),(76.05,0.13,0.27)]:
    far=(2*hter+diff)/2; frr=(2*hter-diff)/2
    print(f"  acc={acc} HTER={hter} |FAR-FRR|={diff} => FAR,FRR = {far:.3f},{frr:.3f} (or swapped); implied error ~{hter}% balanced, cannot coexist with {100-acc:.2f}% overall error unless different split/threshold/subset. FLAG source values.")
# Table VI
accs=[82,70,85,87,80,70]; errs=[100-a for a in accs]
show("Table VI APCERs",errs); show("mean APCER",sum(errs)/len(errs),"21.0"); show("max APCER",max(errs),"30")
show("ACER (30+4)/2",(30+4)/2,"17.0")
times=[0.56,0.48,0.51,0.57,0.49,0.51,0.49]
show("Table VI mean time all 7",sum(times)/len(times),"0.516")
show("mean time attacks only 6",sum(times[1:])/6)
show("throughput 60/0.516",60/(sum(times)/len(times)),"orig ~116/min")

print("\n== UUID / backoff / rule of three ==")
n=10**6
show("pcoll approx n^2/2^123",n*n/2**123,"9.4e-26")
show("pcoll n(n-1)/(2*2^122)",n*(n-1)/(2*2**122))
show("pcoll exact-ish 1-exp(-n(n-1)/(2*2^122))",1-math.exp(-n*(n-1)/(2*2**122)))
print(" Manuscript Eq2: p~1-exp(-n^2/(2*2^122)) ~ n^2/2^123; numeric 9.4e-26 CORRECT (1e12/1.06e37).")
show("2^123",2**123)
delays=[min(60,1*2**k) for k in range(8)]
show("backoff delays t0=1 cap60 k=0..7",delays); show("sum",sum(delays),"183")
print(" Ambiguity: 8 attempts = 7 retries after first failure, but text says 'first eight retry delays' sum183. If attempt1 immediate +7 retries delays 1,2,4,8,16,32,60 sum=123. Fig2 'after 8 attempts' vs Eq4 indexing must be defined.")
for nn in [300,600,2400,1800]:
    show(f"rule-of-three 3/{nn} %",300/nn)
    show(f" exact 95% upper 1-0.05^(1/{nn}) %",100*(1-0.05**(1/nn)))
    show(f" Wilson upper 0/{nn} %",wilson(0,nn)[1])
print(" Claimed: 300->~1% exact0.99 OK; 600->0.5 OK; orig 2400->0.125 OK approx (exact 0.1248).")

print("\n== Latency Table XIV / throughput ==")
stages={"det":3.795,"emb":11.156,"match":0.084,"lbp":2.244}
show("sum det+emb+match+lbp ms (excl write/sync/camera)",sum(stages.values()))
show("throughput faces/min at that sum",60000/sum(stages.values()))
show("det+emb+match",3.795+11.156+0.084); show("faces/min",60000/(3.795+11.156+0.084))
show("sync clean per-event throughput/min 60000/10.164",60000/10.164)
show("sync fault 60000/20.235",60000/20.235)
show("sync fault/clean ratio",20.235/10.164)
print(" Means/SD/min/max cannot verify without raw timings; max>>mean (det 18.132 vs mean3.795 SD0.739 =19.4 SD; emb 58.317 vs 11.156 SD2.225=21.2 SD) => heavy outliers/warmup, median/IQR needed. LBP 9.020 vs 2.244/0.281=24 SD.")
for name,mean,sd,mx in [("det",3.795,0.739,18.132),("emb",11.156,2.225,58.317),("match",0.084,0.019,0.164),("lbp",2.244,0.281,9.020),("syncC",10.164,5.460,51.804),("syncF",20.235,3.832,81.406)]:
    show(f"{name} max z",(mx-mean)/sd)
show("VIII-M det 4.30 vs TableXIV 3.795 diff %",100*(4.30-3.795)/3.795)
show("VIII-M emb 12.58 vs 11.156 diff %",100*(12.58-11.156)/11.156)
print(" 561-image subset provenance unexplained; matching 200 trials/10 templates not scalable claim; sync latency is ASGI in-process, NOT network/biometric latency - must not sum into Ttotal Eq20 without write/camera/liveness-classifier (SVM predict time missing, only LBP extraction).")

print("\n== Android Table XV timing ==")
runs=[("C",42.1),("B",52.7),("D",52.7),("E",109.5),("F",514.5),("ACK",277.3),("KILL+ACK",393.6),("KILL",53.8)]
for name,t in runs:
    show(f"{name} {t}s/300 ms/event, events/min", (round(1000*t/300,1), round(60*300/t,1)))
show("F/C ratio",514.5/42.1,"text compares 514.5 vs 42.1")
show("recording 2.5-3.8s/300 ms/event",(2500/300,3800/300),"8.4-12.8 (2.5/300=8.33 rounds 8.3 not 8.4; implies unrounded 2.52s)")
show("ACK retransmitted events 78/300 %",pct(78,300)); show("111 retransmissions/78 events",111/78)
print(" Expected ack-loss: if each delivery ack lost p=.3 independently and retry until ack, expected extra deliveries per event = p/(1-p)=0.4286 => ~128.6 extra for 300, events with >=1 extra ~90. Observed 111/78 plausible. KILL+ACK 124 similar. Cannot verify without per-attempt logs; F 40% pre-storage rejection produces 0 post-storage redeliveries by construction, retry count unknown.")
print(" Deliberate attribution: 900 at end of run D attributed 300 each to C,B,D in table - footnote says so, but row-wise reading implies each run had own duplicate test. Also total stored 2400 unique across runs requires server reset / distinct UUIDs per run - not stated; if same server DB cumulative, 'stored 300/run' is per-run count.")
show("timestamp server-device range sec",(4.4,518.6),"518.6 ~ F sync 514.5+recording, plausible")
show("software server-arrival deviation mean/max ms",(12.86,72.42),"cannot verify, no raw")
print("\n== Other derivable ==")
show("EMP0000-EMP0039 count",40,"300/40=7.5 cycles/run, sequence check wraps")
show("Fig2 5 events deliveries 5 rows x2",5*2,"10 deliveries, 5 suppressed")
show("normalisation (0-127.5)/128,(255-127.5)/128",((0-127.5)/128,(255-127.5)/128))
show("cosine thr 0.330 -> Euclidean sqrt(2-2t)",math.sqrt(2-2*0.330))
show("SFace published 99.40 vs measured 99.37 diff pp",99.40-99.37)
print("DONE")
