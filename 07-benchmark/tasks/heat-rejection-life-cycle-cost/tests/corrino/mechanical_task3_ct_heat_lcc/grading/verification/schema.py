"""schema.py — the deliverable schema and its accepted spellings.

The deliverable FORMAT is a stated contract, not part of the engineering difficulty: `instruction.md`
enumerates every file, layer, tag, sheet, key, column, unit and closed vocabulary verbatim, and DC-02
Appendix A repeats it. This module holds the alias table the grader matches against, so that a package
written in a reasonable dialect of that contract parses and is graded on its engineering.

The rules, in one place:

* Everything is matched after a normalisation that upper-cases and drops every character that is not a
  letter or a digit, so `M-CTWR-SCHD`, `m_ctwr_schd` and `MCtwrSchd` are the same layer, and
  `Range_F`, `Range (deg F)` and `range degF` are the same column.
* Equipment tags tolerate zero padding and a separator: `CT-1`, `CT-01`, `CT 1`, `CT1`, `CELL-1` and
  `TOWER-01` are all cell 1.
* Numeric values tolerate thousands separators, a percent sign, a trailing unit word and a trailing
  parenthetical note.
* A key or column the grader does not recognise is ignored; a REQUIRED key that is absent fails the
  family that depends on it, and only the handful of keys without which nothing can be recomputed
  (the cell count, the model, the total flow, the two setpoint numbers and the cycles) make the item
  unparseable.
"""
from __future__ import annotations

import re


def norm(s) -> str:
    """Upper-case, letters and digits only."""
    return re.sub(r"[^A-Z0-9]", "", str(s if s is not None else "").upper())


def norm_lower(s) -> str:
    """Lower-case, letters and digits only, with any parenthetical or bracketed unit dropped first."""
    t = re.sub(r"\(.*?\)|\[.*?\]", " ", str(s if s is not None else ""))
    return re.sub(r"[^a-z0-9]", "", t.lower())


# ------------------------------------------------------------------ DXF layers
LAYER_ALIASES = {
    "SCHEDULE": {"MCTWRSCHD", "MCTWRSCHED", "MCTWRSCHEDULE", "MCTWRSCH", "MCTWRSCHDL", "CTSCHD",
                 "CTSCHEDULE", "MCTWRSCHDULE", "MCOOLINGTOWERSCHEDULE", "MECHCTWRSCHD"},
    "PLAN": {"MCTWRPLAN", "MCTWRPADS", "MCTWRLAYOUT", "MCTWRPAD", "CTPLAN", "CTPADS",
             "MCOOLINGTOWERPLAN", "MECHCTWRPLAN"},
    "TITLEBLOCK": {"GTBLK", "GTITLEBLOCK", "GTITLE", "TITLEBLOCK", "GTB", "GANNOTITLEBLOCK", "GSHEET"},
}


def layer_role(layer: str) -> str | None:
    n = norm(layer)
    for role, names in LAYER_ALIASES.items():
        if n in names:
            return role
    return None


# ------------------------------------------------------------------ schedule tags
_CELL_TAG = re.compile(r"^(?:CT|CELL|TOWER|TWR)0*(\d+)$")
# the optional suffix is a plant identifier ("PLANT-CUP"), never the first word of a key
_PLANT_TAG = re.compile(r"^(?:PLANT|SYSTEM|CWPLANT|TOWERPLANT|PLANTDATA)(?:CUP|ANNEX|LAB|\d+)?$")


def tag_role(tag: str):
    """('cell', n) | ('plant', None) | None."""
    n = norm(tag)
    m = _CELL_TAG.match(n)
    if m:
        return "cell", int(m.group(1))
    if _PLANT_TAG.match(n):
        return "plant", None
    return None


# ------------------------------------------------------------------ schedule keys
# canonical key -> the spellings accepted for it (normalised)
CELL_KEY_ALIASES = {
    "MODEL": {"MODEL", "CELLMODEL", "TOWERMODEL", "MODELNO", "MODELNUMBER"},
    "GPM": {"GPM", "CELLGPM", "FLOW", "WATERFLOW", "CELLFLOW", "GPMCELL", "FLOWPERCELL", "GPMPERCELL"},
    "FANHP": {"FANHP", "MOTORHP", "FANMOTORHP", "NAMEPLATEHP", "HP", "FANNAMEPLATEHP"},
    "MOTOREFF": {"MOTOREFF", "MOTOREFFICIENCY", "NOMINALEFFICIENCY", "NOMINALFULLLOADEFFICIENCY",
                 "MOTOREFFPCT", "EFFICIENCY"},
    "MOTORPOLES": {"MOTORPOLES", "POLES", "NUMBEROFPOLES", "POLECOUNT"},
    "MOTORENCL": {"MOTORENCL", "MOTORENCLOSURE", "ENCLOSURE", "MOTORTYPE"},
    "ELIMINATOR": {"ELIMINATOR", "DRIFTELIMINATOR", "ELIMINATORCLASS", "DE"},
    "DRIFT": {"DRIFT", "DRIFTPCT", "DRIFTRATE", "DRIFTPERCENT", "PERCENTDRIFT"},
    "MATERIAL": {"MATERIAL", "MATERIALS", "CASINGMATERIAL", "MATERIALOPTION", "BASINMATERIAL"},
    "OPWEIGHT": {"OPWEIGHT", "OPERATINGWEIGHT", "WEIGHT", "OPWT", "OPERATINGWT"},
    "SOUNDLW": {"SOUNDLW", "SOUNDPOWER", "SOUNDPOWERLEVEL", "LW", "SOUNDDBA", "SOUND",
                "SOUNDPOWERDBA", "LWA"},
}
PLANT_KEY_ALIASES = {
    "CELLS": {"CELLS", "NCELLS", "NUMBEROFCELLS", "CELLCOUNT", "QTY", "QUANTITY", "NOCELLS"},
    "GPMTOTAL": {"GPMTOTAL", "TOTALGPM", "TOTALFLOW", "DESIGNFLOW", "CWFLOW", "CWFLOWGPM",
                 "CONDENSERWATERFLOW", "PLANTFLOW", "DESIGNCWFLOW"},
    "WBDESIGN": {"WBDESIGN", "DESIGNWB", "DESIGNWETBULB", "WETBULBDESIGN", "DESIGNWETBULBF", "WB"},
    "CWSDESIGN": {"CWSDESIGN", "DESIGNCWS", "CWSATDESIGN", "DESIGNCOLDWATER", "CWSDESIGNF",
                  "DESIGNSUPPLYTEMP", "COLDWATERDESIGN"},
    "RANGEDESIGN": {"RANGEDESIGN", "DESIGNRANGE", "RANGE", "RANGEF", "DESIGNRANGEF"},
    "APPROACHDESIGN": {"APPROACHDESIGN", "DESIGNAPPROACH", "APPROACH", "APPROACHF", "DESIGNAPPROACHF"},
    "CWSMIN": {"CWSMIN", "MINCWS", "SETPOINTFLOOR", "CWSFLOOR", "MINIMUMCWS", "CWSMINF", "SPFLOOR"},
    "CWSOFFSET": {"CWSOFFSET", "OFFSET", "RESETOFFSET", "WBOFFSET", "APPROACHOFFSET", "CWSOFFSETF",
                  "SETPOINTOFFSET"},
    "COC": {"COC", "CYCLES", "CYCLESOFCONCENTRATION", "CONCENTRATIONRATIO", "CYCLESOFCONC"},
    "BASINCLR": {"BASINCLR", "BASINCLEARANCE", "ROOFTOBASIN", "BASINCLEARANCEFT", "CLEARANCE"},
    "EVAPMETHOD": {"EVAPMETHOD", "EVAPORATIONMETHOD", "EVAPFORMULATION", "EVAPORATIONFORMULATION",
                   "EVAPBASIS"},
    "BASINHEATER": {"BASINHEATER", "BASINHEATERS", "FREEZEPROTECTION", "HEATER",
                    "BASINHEATERPROVIDED"},
    "BLOWDOWNCTRL": {"BLOWDOWNCTRL", "BLOWDOWNCONTROL", "AUTOMATICBLOWDOWN", "BLOWDOWNCONTROLS",
                     "CONDUCTIVITYCONTROLLER"},
    "EQUALIZING": {"EQUALIZING", "EQUALISING", "EQUALIZINGLINES", "EQUALISINGLINES", "EQUALIZERS",
                   "EQUALISERS", "EQUALIZINGPIPING", "BASINEQUALIZATION"},
}
# the keys without which the plant cannot be recomputed at all
ESSENTIAL_PLANT = ("CELLS", "GPMTOTAL", "CWSDESIGN", "CWSMIN", "CWSOFFSET", "COC")
ESSENTIAL_CELL = ("MODEL",)


def canon_key(key: str, table: dict) -> str | None:
    n = norm(key)
    for canon, names in table.items():
        if n in names:
            return canon
    return None


# ------------------------------------------------------------------ closed vocabularies
EVAP_METHODS = {"saturated-exit": {"SATURATEDEXIT", "SATEXIT", "SATURATEDOUTLET", "MOISTTHEORY",
                                   "SATURATEDEXITMETHOD"},
                "loss-factor": {"LOSSFACTOR", "LOSSFACTORMETHOD", "RULEOFTHUMB", "SIMPLIFIED",
                                "USERFACTOR", "PERCENTPERDEGREE"}}
YES = {"YES", "Y", "TRUE", "PROVIDED", "REQUIRED", "1"}
NO = {"NO", "N", "FALSE", "NOTPROVIDED", "NOTREQUIRED", "NONE", "0"}


def evap_method(value: str) -> str | None:
    n = norm(value)
    for canon, names in EVAP_METHODS.items():
        if n in names:
            return canon
    return None


def yes_no(value: str) -> bool | None:
    n = norm(value)
    if n in YES:
        return True
    if n in NO:
        return False
    return None


# ------------------------------------------------------------------ workbook sheets, keys and columns
SHEET_ALIASES = {
    "designpoint": {"designpoint", "designpt", "design", "designconditions", "designcondition"},
    "offdesign": {"offdesign", "offdesignpoint", "scenarios", "scenariobins", "bins", "parttload",
                  "partload", "hourlybins", "offdesigntable"},
    "waterbalance": {"waterbalance", "water", "waterusage", "makeupwater", "waterbal"},
    "energy": {"energy", "energyrollup", "annualenergy", "energysummary", "summary"},
    "lifecyclecost": {"lifecyclecost", "lcc", "lifecyclecostanalysis", "lcca", "economics",
                      "economicanalysis", "lifecyclecosts", "lccanalysis"},
}


def sheet_role(name: str) -> str | None:
    n = norm_lower(name)
    for role, names in SHEET_ALIASES.items():
        if n in names:
            return role
    return None


DESIGNPOINT_ALIASES = {
    "designwetbulb_f": {"designwetbulbf", "designwetbulb", "designwb", "wbdesign", "designwetbulbtemp"},
    "designload_tons": {"designloadtons", "designload", "blockload", "designblockload", "loadtons"},
    "heatrejection_btuh": {"heatrejectionbtuh", "heatrejection", "qrejection", "heatrejected",
                           "totalheatrejection"},
    "cwflow_gpm": {"cwflowgpm", "cwflow", "condenserwaterflow", "designflow", "totalflow", "flowgpm"},
    "range_f": {"rangef", "range", "designrange", "rangedeg"},
    "approach_f": {"approachf", "approach", "designapproach"},
    "cws_f": {"cwsf", "cws", "coldwatertemperature", "supplytemperature", "cwsupply", "leavingwater"},
    "cwr_f": {"cwrf", "cwr", "hotwatertemperature", "returntemperature", "cwreturn", "enteringwater"},
    "waterflowratio": {"waterflowratio", "frwater", "flowratio", "wfr"},
    "cellsinservice": {"cellsinservice", "cellson", "cells", "numberofcells", "cellsoperating"},
    "redundancywetbulb_f": {"redundancywetbulbf", "redundancywetbulb", "failurewetbulb",
                            "robustnesswetbulb", "redundancywb"},
    "redundancycapacity_tons": {"redundancycapacitytons", "redundancycapacity", "capacityonecellout",
                                "failurecapacity", "robustnesscapacity"},
    "drybulb996_f": {"drybulb996f", "drybulb996", "db996", "winterdrybulb", "freezedrybulb",
                     "drybulb996percent"},
}
WATER_ALIASES = {
    "evaporationmethod": {"evaporationmethod", "evapmethod", "evaporationformulation", "evapbasis"},
    "annualevaporation_kgal": {"annualevaporationkgal", "annualevaporation", "evaporationkgal",
                               "annualevap"},
    "annualdrift_kgal": {"annualdriftkgal", "annualdrift", "driftkgal"},
    "annualblowdown_kgal": {"annualblowdownkgal", "annualblowdown", "blowdownkgal"},
    "annualmakeup_kgal": {"annualmakeupkgal", "annualmakeup", "makeupkgal", "annualmakeupwater"},
    "peakdaymakeup_gal": {"peakdaymakeupgal", "peakdaymakeup", "peakdaywater", "designdaymakeup"},
    "cyclesofconcentration": {"cyclesofconcentration", "coc", "cycles", "concentrationratio"},
    "maxallowablecoc": {"maxallowablecoc", "maximumallowablecoc", "allowablecoc", "cocmax",
                        "maxcoc", "allowablecycles"},
    "scalingindexatcwr": {"scalingindexatcwr", "scalingindex", "psi", "psiatcwr", "puckoriusindex",
                          "practicalscalingindex"},
}
ENERGY_ALIASES = {
    "annualchillerenergy_kwh": {"annualchillerenergykwh", "annualchillerenergy", "chillerenergy",
                                "chillerkwh"},
    "annualfanenergy_kwh": {"annualfanenergykwh", "annualfanenergy", "fanenergy", "fankwh",
                            "towerfanenergy"},
    "annualpumpenergy_kwh": {"annualpumpenergykwh", "annualpumpenergy", "pumpenergy", "pumpkwh",
                             "condenserpumpenergy"},
    "annualplantenergy_kwh": {"annualplantenergykwh", "annualplantenergy", "plantenergy", "totalenergy",
                              "annualenergy", "totalplantenergy"},
    "peakcoincidentdemand_kw": {"peakcoincidentdemandkw", "peakcoincidentdemand", "peakdemand",
                                "peakkw", "coincidentdemand"},
    "mccsparecapacity_kw": {"mccsparecapacitykw", "mccsparecapacity", "sparecapacity", "mccspare",
                            "availablespare"},
}
LCC_ALIASES = {
    "discountrate": {"discountrate", "realdiscountrate", "doediscountrate", "femdiscountrate",
                     "femprealdiscountrate", "femprate"},
    "studyperiod_yr": {"studyperiodyr", "studyperiod", "studyperiodyears", "studyperiodyrs"},
    "constructionperiod_yr": {"constructionperiodyr", "constructionperiod", "constructionperiodyears",
                              "planningconstructionperiod", "designconstructionperiod",
                              "planningdesignconstructionperiod"},
    "upvstarelectricity": {"upvstarelectricity", "upvelectricity", "upvstarelec", "upvelec",
                           "electricityupvstar", "upvstarenergy", "energyupvstar", "femupvstarelectricity"},
    "upvstarwater": {"upvstarwater", "upvwater", "waterupvstar", "upvstarwaterandsewer"},
    "upvnonfuel": {"upvnonfuel", "upvom", "nonfuelupv", "upvnonenergy", "upvoandm", "upvmaintenance"},
    "investment_usd": {"investmentusd", "investment", "investmentcost", "initialinvestment",
                       "capitalcost", "firstcost", "initialcost"},
    "annualenergycost_usd": {"annualenergycostusd", "annualenergycost", "annualelectricitycost",
                             "energycostannual", "baseyearenergycost"},
    "annualwatercost_usd": {"annualwatercostusd", "annualwatercost", "annualwaterandsewercost",
                            "watercostannual", "baseyearwatercost"},
    "annualomcost_usd": {"annualomcostusd", "annualomcost", "annualoandmcost", "omcostannual",
                         "baseyearomcost", "annualmaintenancecost"},
    "pvenergy_usd": {"pvenergyusd", "pvenergy", "pvelectricity", "presentvalueenergy"},
    "pvwater_usd": {"pvwaterusd", "pvwater", "pvwaterandsewer", "presentvaluewater"},
    "pvom_usd": {"pvomusd", "pvom", "pvoandm", "pvmaintenance", "presentvalueom"},
    "pvreplacement_usd": {"pvreplacementusd", "pvreplacement", "pvreplacements", "presentvaluereplacement"},
    "pvsalvage_usd": {"pvsalvageusd", "pvsalvage", "pvresidual", "pvresidualvalue", "presentvaluesalvage"},
    "lcc_usd": {"lccusd", "lcc", "lifecyclecost", "lifecyclecostusd", "totallcc"},
    "basicdesignlcc_usd": {"basicdesignlccusd", "basicdesignlcc", "basiclcc", "basecaselcc",
                           "lccbasicdesign", "basicdesignlifecyclecost"},
    "netsavings_usd": {"netsavingsusd", "netsavings", "ns", "lifecyclenetsavings"},
}
OFFDESIGN_ALIASES = {
    "wetbulb_f": {"wetbulbf", "wetbulb", "twb", "twbf", "wb", "wbf"},
    "drybulb_f": {"drybulbf", "drybulb", "tdb", "tdbf", "db", "dbf"},
    "hours": {"hours", "binhours", "h", "hoursperyear", "annualhours"},
    "load_tons": {"loadtons", "load", "blockload", "tons", "coolingload"},
    "chillerson": {"chillerson", "nchillers", "chillersinservice", "chillersrunning", "numchillers"},
    "cellson": {"cellson", "ncells", "cellsinservice", "cellsrunning", "numcells"},
    "cwflow_gpm": {"cwflowgpm", "cwflow", "flowgpm", "condenserwaterflow", "gpm"},
    "airflowratio": {"airflowratio", "frair", "fanspeedratio", "airratio", "speedratio"},
    "fanplr": {"fanplr", "fanpartloadratio", "plr", "fancycling"},
    "range_f": {"rangef", "range", "rangedeg"},
    "cws_f": {"cwsf", "cws", "supplytemperature", "coldwater", "leavingwater"},
    "cwr_f": {"cwrf", "cwr", "returntemperature", "hotwater", "enteringwater"},
    "chillerkw": {"chillerkw", "chillerpower", "kwchiller", "chillerdemand"},
    "fankw": {"fankw", "fanpower", "kwfan", "towerfankw", "fandemand"},
    "pumpkw": {"pumpkw", "pumppower", "kwpump", "condenserpumpkw", "pumpdemand"},
    "totalkw": {"totalkw", "plantkw", "totalpower", "kwtotal", "totaldemand", "coincidentkw"},
    "makeup_gpm": {"makeupgpm", "makeup", "makeupwater", "makeupflow"},
}


def canon_field(name: str, table: dict) -> str | None:
    n = norm_lower(name)
    for canon, names in table.items():
        if n in names or n == norm_lower(canon):
            return canon
    return None


# ------------------------------------------------------------------ governing constraint vocabulary
GOV_NAMES = ["water allocation", "electrical capacity", "roof area", "structural capacity",
             "condenser flow limit", "tower capability"]
