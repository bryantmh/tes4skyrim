"""Which subrecords of each TES5 record hold FormIDs, and where, from xEdit's wbDefinitionsTES5.pas.

See: docs/commentary/tes5_import_override.md#restating-a-copied-record
"""

from functools import lru_cache
from typing import NamedTuple


class Every(NamedTuple):
    """A payload of `stride`-byte entries with a FormID at each of `offsets` in an entry."""

    stride: int
    offsets: tuple


#: A payload that is one FormID or a run of them.
RUN = Every(4, (0,))


def _runs(tags: str) -> dict:
    """{subrecord: RUN} for the space-separated `tags`."""
    return dict.fromkeys((tag.encode() for tag in tags.split()), RUN)


#: Fields that mean the same in every record type that has them.
_COMMON = {**_runs('KWDA EFID SPLO YNAM ZNAM EITM ETYP MDOB SPOR OCOR GWOR ECOR'),
           b'DSTD': (8, 12), b'CNTO': (0,), b'COED': (0, 4)}

_REFERENCE = {
    **_runs('NAME XLCN XOWN XEZN XLIB XATR XEMI XMBR XLRT XLRL XHOR XMRC XLTW XCZR XCZC XSPC XTNM XLRM XPOD '
            'LNAM INAM TNAM'),
    b'XESP': (0,), b'XNDP': (0,), b'XTEL': (0,), b'XLOC': (4,), b'XPWR': (0,), b'XLKR': (0, 4), b'XAPR': (0,),
}

_LEVELED = {b'LVLO': (4,), **_runs('LVLG')}

_BY_RECORD = {
    b'ACHR': _REFERENCE, b'REFR': _REFERENCE, b'PGRE': _REFERENCE, b'PHZD': _REFERENCE,
    b'ACTI': _runs('SNAM VNAM WNAM KNAM'),
    b'ADDN': _runs('SNAM'),
    b'ALCH': {b'ENIT': (8, 16)},
    b'AMMO': {b'DATA': (0,)},
    b'ARMA': _runs('RNAM NAM0 NAM1 NAM2 NAM3 MODL SNDD ONAM'),
    b'ARMO': _runs('BIDS BAMT RNAM MODL TNAM'),
    b'ASPC': _runs('SNAM RDAT BNAM'),
    b'BOOK': _runs('INAM'),
    b'CAMS': _runs('MNAM'),
    b'CELL': _runs('LTMP XLCN XCLR XCWT XILL XCCM XCAS XEZN XCMO XCIM XOWN XLRL'),
    b'CLMT': {b'WLST': Every(12, (0, 8))},
    b'COBJ': _runs('CNAM BNAM'),
    b'COLL': _runs('CNAM'),
    b'CONT': _runs('SNAM QNAM'),
    b'CPTH': _runs('ANAM SNAM'),
    b'DIAL': _runs('BNAM QNAM'),
    b'DLBR': _runs('QNAM SNAM'),
    b'DLVW': _runs('QNAM BNAM TNAM'),
    b'DOBJ': {b'DNAM': Every(8, (4,))},
    b'DOOR': _runs('SNAM ANAM BNAM TNAM'),
    b'DUAL': {b'DATA': (0, 4, 8, 12, 16)},
    b'ECZN': {b'DATA': (0, 4)},
    b'EFSH': {b'DATA': (244, 308)},
    b'ENCH': {b'ENIT': (28, 32)},
    b'EQUP': _runs('PNAM'),
    b'EXPL': {b'DATA': (0, 4, 8, 12, 16, 20)},
    b'FACT': {b'XNAM': (0,), **_runs('JAIL WAIT STOL PLCN CRGR JOUT VEND VENC')},
    b'FLOR': _runs('PFIG SNAM'),
    b'FLST': _runs('LNAM'),
    b'FSTP': _runs('DATA'),
    b'FSTS': _runs('DATA'),
    b'FURN': _runs('KNAM NAM1 FNMK'),
    b'HAZD': {**_runs('MNAM'), b'DNAM': (24, 28, 32, 36)},
    b'HDPT': _runs('HNAM TNAM CNAM RNAM'),
    b'IDLE': _runs('ANAM'),
    b'IDLM': _runs('IDLA'),
    b'INFO': {b'TRDT': (16,), **_runs('TPIC PNAM TCLT DNAM SNAM LNAM ANAM TWAT ONAM')},
    b'IPCT': _runs('DNAM ENAM SNAM NAM1 NAM2'),
    b'IPDS': _runs('PNAM'),
    b'LAND': {b'BTXT': (0,), b'ATXT': (0,)},
    b'LCTN': {**_runs('PNAM NAM1 FNAM MNAM NAM0 RCPR RCUN RCSR ACID LCID'),
              **dict.fromkeys((b'ACPR', b'LCPR', b'ACEP', b'LCEP'), Every(12, (0, 4))),
              **dict.fromkeys((b'ACUN', b'LCUN'), Every(12, (0, 4, 8))),
              **dict.fromkeys((b'ACSR', b'LCSR'), Every(16, (0, 4, 8))),
              **dict.fromkeys((b'ACEC', b'LCEC', b'RCEC'), (0,))},
    b'LIGH': _runs('SNAM LNAM'),
    b'LSCR': _runs('NNAM'),
    b'LTEX': _runs('TNAM MNAM GNAM'),
    b'LVLI': _LEVELED, b'LVLN': _LEVELED, b'LVSP': _LEVELED,
    b'MATT': _runs('PNAM HNAM'),
    b'MESG': _runs('INAM QNAM'),
    b'MGEF': {b'SNDD': Every(8, (4,)), **_runs('ESCE'),
              b'DATA': (8, 24, 32, 36, 72, 76, 92, 96, 100, 108, 116, 120, 124, 132, 136)},
    b'MSTT': _runs('SNAM'),
    b'MUSC': _runs('TNAM'),
    b'NPC_': {b'SNAM': (0,), b'ATKD': (8, 28), b'PRKR': (0,),
              **_runs('INAM VTCK TPLT RNAM WNAM ANAM ATKR PKID CNAM PNAM HCLF GNAM CSCR CSDI DOFT SOFT DPLT CRIF '
                      'FTST')},
    b'OTFT': _runs('INAM'),
    b'PACK': {b'PKCU': (4,), **_runs('QNAM TPIC INAM IDLA')},
    b'PERK': _runs('NNAM'),
    b'PROJ': {b'DATA': (16, 20, 36, 40, 56, 60, 64, 84, 88)},
    b'QUST': {b'ALLA': (0,), **_runs('QTGL NAM0 ALFR ALUA ALRT ALEQ ALCO ALDN ALSP ALFC ALPC VTCK ALFL KNAM')},
    b'RACE': {b'DNAM': (0, 4), b'ATKD': (8, 28),
              **_runs('WNAM VTCK HCLF ATKR GNAM NAM4 NAM5 NAM7 ONAM LNAM MTYP QNAM UNES WKMV RNMV SWMV FLMV SNMV '
                      'SPMV RPRM AHCM FTSM DFTM RPRF AHCF FTSF DFTF NAM8 RNAM HEAD TINC TIND')},
    b'REGN': {b'RDSA': Every(12, (0,)), b'RDWT': Every(12, (0, 8)), b'RDOT': Every(52, (0,)),
              **_runs('WNAM RDMO RDGS')},
    b'RELA': {b'DATA': (0, 4, 12)},
    b'RFCT': _runs('DATA'),
    b'SCEN': _runs('DATA PNAM'),
    b'SCRL': {b'SPIT': (32,)},
    b'SHOU': {b'SNAM': (0, 4)},
    b'SLGM': _runs('NAM0'),
    b'SMBN': _runs('PNAM SNAM'),
    b'SMEN': _runs('PNAM SNAM'),
    b'SMQN': _runs('PNAM SNAM NNAM'),
    b'SNCT': _runs('PNAM'),
    b'SNDR': _runs('GNAM SNAM ONAM'),
    b'SOUN': _runs('SDSC'),
    b'SPEL': {b'SPIT': (32,)},
    b'STAT': {b'DNAM': (4,)},
    b'TACT': _runs('SNAM VNAM'),
    b'TREE': _runs('PFIG SNAM'),
    b'WATR': _runs('TNAM SNAM XNAM INAM'),
    b'WEAP': {b'CRDT': (16,), **_runs('BIDS BAMT EFSD INAM WNAM SNAM XNAM NAM7 TNAM UNAM NAM9 NAM8 CNAM')},
    b'WRLD': _runs('LTMP XEZN XLCN WNAM CNAM NAM2 NAM3 ZNAM'),
    b'WTHR': {b'SNAM': (0,), **_runs('MNAM NNAM TNAM GNAM IMSP')},
}

#: {subrecord: the values of its leading u32 type whose next u32 is a FormID}.
TYPED = {b'PLDT': (0, 1, 4, 6), b'PLVD': (0, 1, 4, 6), b'PTDA': (0, 1, 3), b'PDTO': (0,)}


@lru_cache(maxsize=None)
def formid_fields(sig: bytes) -> dict:
    """{subrecord: Every, or the offsets of one struct} for a record type, the common fields included."""
    return {**_COMMON, **_BY_RECORD.get(sig, {})}
