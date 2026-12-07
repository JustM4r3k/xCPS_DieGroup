import subprocess
import os
import shutil
import math
import pandas as pd
import plotly.express as px

###############################################################
# Install libraries: pip install pandas / pip install plotly
#
# TODO: Modify these for your local setup:
#
ROTALUMIS       = "C:/Users/ ... /nl.tue.rotalumis.executables_4.3.0.202509080943/windows/64bit/rotalumis.exe"
XCPS_MODEL_DIR  = "C:/ ... /models"
#
# TODO: List the developed applications below for DSE.
# Applications using one gantry arm in apps1, and
# applications with two gantry arms in apps2.
#
apps1 = ["a1-1-arm.poosl", "a2-1-arm.poosl"] 
apps2 = ["a1.poosl","a2.poosl"]
#
###############################################################

XCPS_MODEL_TEMPLATE = """
import \"parameters.poosl\"
import \"app-manager.poosl\"
import \"platform.poosl\"
import \"${APP}\"

cluster class Everything(p : ModelParameters)
ports
    trace
instances
    mgr : ApplicationManager()
    app : Application()
    plat : Platform(p := p)
channels
    { trace, plat.trace }
    { plat.platform, mgr.plf, app.plf }
    { mgr.app, app.appMgr } 

system
ports
    trace // external trace port, configured via trace.ini
instances
    e : Everything(p := new(ModelParameters) setDefaults
        ${BELTS}
        ${INDEX}
        ${ARM1}
        ${ARM2}
    )
channels
    { trace, e.trace }
"""

# Used by the DSE:
XCPS_MODEL_NAME = "xcps-model-dse.poosl"
MAKESPAN_PREFIX = "Makespan : "
ENERGY_PREFIX   = "Energy   : "

# Constants from parameter calls in the POOSL model:
S_BELT = "addSlowBelts"
N_BELT = "addNormalBelts"
F_BELT = "addFastBelts"
S_INDEX = "addSlowIndex"
N_INDEX = "addNormalIndex"
F_INDEX = "addFastIndex"
S_ARM1 = "addSlowArm1"
N_ARM1 = "addNormalArm1"
F_ARM1 = "addFastArm1"
S_ARM2 = "addSlowArm2"
N_ARM2 = "addNormalArm2"
F_ARM2 = "addFastArm2"

material_cost = {
    S_BELT  : 510,
    N_BELT  : 929,
    F_BELT  : 1244,
    
    S_INDEX : 133,
    N_INDEX : 334,
    F_INDEX : 819,
    
    S_ARM1  :  798,
    N_ARM1  :  999,
    F_ARM1  : 1229,
    
    S_ARM2  :  798,
    N_ARM2  :  999,
    F_ARM2  : 1229,
    
    "-"     : 0
}

# Platform design space:
belts = [S_BELT, N_BELT, F_BELT]
index = [S_INDEX, N_INDEX, F_INDEX]
arm1  = [S_ARM1, N_ARM1, F_ARM1]
arm2  = [S_ARM2, N_ARM2, F_ARM2]

DEFAULT_BELTS = N_BELT
DEFAULT_INDEX = N_INDEX
DEFAULT_ARM1 = N_ARM1
DEFAULT_ARM2 = N_ARM2

#####################################################################################
# Below is the aspect model of profit prediction, you have to fill this in yourself!
#####################################################################################

def computeBOM(b, i, a1, a2):
    bom = 0
    bom = bom + material_cost[b] + material_cost[i] + material_cost[a1]
    if (a2 == S_ARM2) or (a2 == N_ARM2) or (a2 == F_ARM2):
        bom = bom + material_cost[a2]
    return bom

def computeProfit(mks, a, b, i, a1, a2):
    DEFAULT_BOM = material_cost[DEFAULT_BELTS] + material_cost[DEFAULT_INDEX] + material_cost[DEFAULT_ARM1] + material_cost[DEFAULT_ARM2]
    DEFAULT_MAKESPAN = 270.96

    # TODO: Make an aspect model of the profit calculation here
    bom = computeBOM(b, i, a1, a2)                                                                 # bill-of-material of this configuration
    selling_price = 1.2*(bom + 1000)                                                               # selling price of this configuration
    sales_volume = max(0, 1500 + 2 * (5113.20-selling_price) + 25 * (DEFAULT_MAKESPAN - mks))      # expected sales volume
    profit = sales_volume * (selling_price - bom)                                                  # expected profit

    return (profit, selling_price, sales_volume, bom)   

#####################################################################################
# Modification of things below at your own risk!
#####################################################################################

def prepareDSEwork(workdir):
    if not os.path.isdir(workdir):
        os.makedirs(workdir)
    # Copy the relevant files to the workDir
    for f in os.listdir(XCPS_MODEL_DIR):
        if f.find(".poosl") > 0:
            src = os.path.join(XCPS_MODEL_DIR, f)
            dst = os.path.join(workdir, f)
            shutil.copy(src, dst)
    # Create a trace.ini file:
    traceIni = os.path.join(XCPS_MODEL_DIR, "trace.ini")
    traceIniFileName = os.path.join(workdir, "trace.ini")
    shutil.copyfile(traceIni, traceIniFileName)
    return (traceIniFileName, XCPS_MODEL_TEMPLATE)

def createModel(workdir, m, app, belts, index, arm1, arm2):
    modelFileName = os.path.join(workdir, XCPS_MODEL_NAME)
    modelFile = open(modelFileName, "w")
    m = m.replace("${APP}", app)
    m = m.replace("${BELTS}", belts)
    m = m.replace("${INDEX}", index)
    m = m.replace("${ARM1}", arm1)
    m = m.replace("${ARM2}", arm2)
    modelFile.write(m)
    modelFile.close()
    return modelFileName

def parseMakespanEnergy(out):
    makespan = -1
    energy = -1
    for line in out.split("\n"):
        line = line.strip()
        idx = line.find(MAKESPAN_PREFIX)
        if idx >= 0:
            makespan = float(line[idx + len(MAKESPAN_PREFIX):])
        idx = line.find(ENERGY_PREFIX)
        if idx >= 0:
            energy = float(line[idx + len(ENERGY_PREFIX):])
    return (makespan, energy)

def runPerformanceModel(traceIni, workdir, m, a, b, i, a1, a2):
    mf = createModel(workdir, m, a, b, i, a1, a2)
    proc = subprocess.run([ROTALUMIS, "--stdlib", "-e", traceIni, "--poosl", mf], capture_output=True, cwd=workdir)
    if proc.returncode == 0 :
        (makespan, energy) = parseMakespanEnergy(str(proc.stdout.decode("utf-8")))
        if (makespan <= 0) or (energy <= 0):
            print("Model failed : " + a + ", " + b + ", " + i + ", " + a1 + ", " + a2)
        return (makespan, energy)
    else:
        print("Model failed : " + a + ", " + b + ", " + i + ", " + a1 + ", " + a2)
        return (-1, -1)
    
def doDSEforTwoArms(workdir, traceIni, m, bes, ixs, a1s, a2s, mks, app, prf, prc, vol, bom, en):
    N = 81 * len(apps2)
    print(f"Exploring 2-arms:\n0 of {N}", end="")
    cnt = 0
    for a in apps2:
        for b in belts:
            for i in index:
                for a1 in arm1:
                    for a2 in arm2:
                        (makespan, energy) = runPerformanceModel(traceIni, workdir, m, a, b, i, a1, a2)
                        cnt = cnt + 1
                        print(f"\r{cnt} of {N}", end="")
                        (profit, price, volume, bill) = computeProfit(makespan, a, b, i, a1, a2)
                        if (makespan > 0) and (energy > 0) and (profit > 0):
                            app.append(a)
                            bes.append(b)
                            ixs.append(i)
                            a1s.append(a1)
                            a2s.append(a2)
                            mks.append(round(makespan, 2))
                            prf.append(math.floor(profit))
                            prc.append(price)
                            vol.append(math.floor(volume))
                            bom.append(bill)
                            en.append(round(energy, 0))
    print("")

def doDSEforOneArm(workdir, traceIni, m, bes, ixs, a1s, a2s, mks, app, prf, prc, vol, bom, en):
    N = 27 * len(apps1)
    print(f"Exploring 1-arm:\n0 of {N}", end="")
    cnt = 0
    for a in apps1:
        for b in belts:
            for i in index:
                for a1 in arm1:
                    (makespan, energy) = runPerformanceModel(traceIni, workdir, m, a, b, i, a1, "")
                    cnt = cnt + 1
                    print(f"\r{cnt} of {N}", end="")
                    (profit, price, volume, bill) = computeProfit(makespan, a, b, i, a1, "-")
                    if (energy > 0) and (makespan > 0) and (profit > 0):
                        app.append(a)
                        bes.append(b)
                        ixs.append(i)
                        a1s.append(a1)
                        a2s.append("-")
                        mks.append(round(makespan, 2))
                        prf.append(math.floor(profit))
                        prc.append(price)
                        vol.append(math.floor(volume))
                        bom.append(bill)
                        en.append(round(energy, 0))
    print("")

def doDSE():
    global data
    workdir = os.path.join(XCPS_MODEL_DIR, "dse-work")
    (traceIni, m) = prepareDSEwork(workdir)
    bes = []
    ixs = []
    a1s = []
    a2s = []
    mks = []
    app = []
    prf = []
    prc = []
    vol = []
    bom = []
    eng = []
    print(f"Design alternatives: {27*len(apps1)} (1 arm), {81*len(apps2)} (2 arms)")
    doDSEforOneArm(workdir, traceIni, m, bes, ixs, a1s, a2s, mks, app, prf, prc, vol, bom, eng)
    doDSEforTwoArms(workdir, traceIni, m, bes, ixs, a1s, a2s, mks, app, prf, prc, vol, bom, eng)
    data = {
        "Makespan"    : mks,
        "Belts"       : bes,
        "Index table" : ixs,
        "Arm 1"       : a1s,
        "Arm 2"       : a2s,
        "Application" : app,
        "Profit"      : prf,
        "Price"       : prc,
        "Volume"      : vol,
        "BOM"         : bom,
        "Energy"      : eng
    }
    df = pd.DataFrame(data)
    fig = px.scatter(df, x="Energy", y="Profit", size="Makespan", color="Application", opacity=0.50, hover_data=["Belts", "Index table", "Arm 1", "Arm 2", "Volume", "Price", "BOM", "Makespan", "Energy"])
    fig.show()

doDSE()
