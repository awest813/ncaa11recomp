"""Shared equipment palettes for the uniform atlas and school guide."""
from ncaa_conferences import SCHOOLS

# Primary, accent, shell, crown stripe, sleeve bands, chest lettering.
# p = primary, a = accent, w = white, k = black. The sleeve pattern
# swaps white and primary on the road. A leading ^ runs over the shoulder.
KITS = {
    'BOSTON': ('841617','ceb888','a','p','','BOSTON COLLEGE'),
    'CALXXX': ('003262','fdb515','p','','aa','CALIFORNIA'),
    'DUKEXX': ('003da5','101820','w','p','ww','DUKE'),
    'NCSTAT': ('cc0000','101820','w','p','ww','WOLFPACK'),
    'PITTSB': ('003594','ffb81c','a','p','aa',''),
    'SMUXXX': ('0033a0','c8102e','w','pap','waw','SMU'),
    'STANFO': ('8c1515','101820','w','','',''),
    'SYRACU': ('000e54','f76900','a','pwp','awa','SYRACUSE'),
    'VIRGIN': ('232d4b','f84c1e','p','awa','awa','VIRGINIA'),
    'VATECH': ('861f41','e5751f','p','','aw','VIRGINIA TECH'),
    'WAKEFO': ('151515','ceb888','k','','aa','WAKE FOREST'),
    'ILLINO': ('13294b','ff5f05','a','pwp','awa','ILLINOIS'),
    'INDIAN': ('990000','f8f9fb','p','w','','INDIANA'),
    'IOWAXX': ('111111','ffcd00','k','a','waw',''),
    'MARYLA': ('ce1126','ffcd00','p','kwk','kwk','MARYLAND'),
    'MICHST': ('18453b','f8f9fb','p','w','ww','MICHIGAN STATE'),
    'MINNES': ('7a0019','ffcc33','p','a','aa','MINNESOTA'),
    'NORTHW': ('4e2a84','151515','p','','waw','NORTHWESTERN'),
    'PURDUE': ('161616','ceb888','a','pwp','aa','PURDUE'),
    'RUTGER': ('cc0033','131313','p','','','RUTGERS'),
    'UCLAXX': ('2774ae','ffd100','dab978','pwp','^waw',''),
    'WISCON': ('c5050c','f8f9fb','w','pwp','ww',''),
    'ARIZON': ('0c234b','ab0520','w','pap','waw','ARIZONA'),
    'AZSTAT': ('8c1d40','ffc627','a','','aa','SUN DEVILS'),
    'BAYLOR': ('154734','ffb81c','p','aa','aa','BAYLOR'),
    'BYUXXX': ('003da5','002e5d','w','pwp','^ww','BYU'),
    'CINCIN': ('151515','e00122','k','','aw','CINCINNATI'),
    'COLORA': ('121212','cfb87c','a','','','COLORADO'),
    'HOUSTO': ('c8102e','101820','p','','ww','HOUSTON'),
    'IOWAST': ('c8102e','f1be48','p','','aa','IOWA STATE'),
    'KANSAS': ('0051ba','e8000d','p','awa','waw','KANSAS'),
    'KANSST': ('512888','b1b3b3','a','pwp','ww',''),
    'OKLAST': ('ec5800','161616','w','','kwk','OKLAHOMA STATE'),
    'TXTECH': ('cc0000','151515','k','pwp','kwk','TEXAS TECH'),
    'UTAHXX': ('cc0000','151515','p','kwk','kwk','UTAH'),
    'WVIRGI': ('002855','eaaa00','p','','aa','WEST VIRGINIA'),
    'ARKANS': ('9d2235','f8f9fb','p','','','ARKANSAS'),
    'AUBURN': ('0c2340','e87722','w','pap','waw','AUBURN'),
    'FLORID': ('0021a5','fa4616','a','pwp','waw',''),
    'MISSOU': ('131313','ffb81c','k','a','aa','MIZZOU'),
    'SCAROL': ('73000a','151515','w','pkp','kwk','CAROLINA'),
    'TEXAAM': ('500000','f8f9fb','p','','','TEXAS A&M'),
    'VANDER': ('121212','cfae70','a','p','aa','VANDERBILT'),
}


# Trouser base and piping. A single plane is often shared between the
# two selections. Keep its design independent of the jersey selection.
TROUSERS = {
    'BOSTON': ('a','p'), 'CALXXX': ('a',''), 'PITTSB': ('a','p'),
    'IOWAXX': ('a','k'), 'UCLAXX': ('dab978','pwp'),
    'KANSST': ('a','pwp'), 'COLORA': ('a',''), 'PURDUE': ('a','p'),
    'AUBURN': ('w','pap'), 'FLORID': ('w','pap'), 'ARIZON': ('w','pap'),
    'BYUXXX': ('w','pwp'), 'WISCON': ('w','pwp'), 'SMUXXX': ('w','pap'),
    'KANSAS': ('w','pap'), 'ILLINO': ('w','pap'), 'SYRACU': ('w','pap'),
    'SCAROL': ('w','pkp'), 'VIRGIN': ('w','pap'), 'DUKEXX': ('w',''),
}


# Cap shell and piping for teams outside the featured and Power Four
# palettes. These colors are menu artwork, independent of game ratings.
CAPS = {
    'AIRFOR':'003594 b6c3d1', 'AKRONX':'13294b c5b783', 'ARKSTX':'cc092f 191919',
    'ARMYXX':'161616 d4bf91', 'BALLST':'ba0c2f ffffff', 'BOISES':'0033a0 d64309',
    'BOWLGR':'4f2c1d fe5000', 'BUFFAL':'005bbb ffffff', 'UCFXXX':'101013 d7b36b',
    'CMICHI':'6a0032 ffc82e', 'COLOST':'1e4d2b c8c372', 'ECUXXX':'592a8a ffc600',
    'EMICHI':'006747 ffffff', 'FRESNO':'db0020 13294b', 'HAWAII':'024731 a5acaf',
    'IDAHOX':'161616 b3a369', 'KENTXX':'003976 eaab00', 'KENTUC':'1756b4 ffffff',
    'LATECH':'003087 cb333b', 'LOUISV':'c60027 101013', 'MARSHA':'00b140 ffffff',
    'MEMPHI':'003087 a4a9ad', 'MIAMOH':'c3142d ffffff', 'MIDTEN':'0066cc c1c6c8',
    'MISSST':'501c31 ffffff', 'NAVYXX':'00205b c5b783', 'NEVADA':'003366 a2aaad',
    'NEWMEX':'ba0c2f a7a8aa', 'NMEXST':'861f41 ffffff', 'NTEXAS':'00853e ffffff',
    'ULMONR':'800029 fdb913', 'NILLIN':'ba0c2f 101013', 'OHIOXX':'00694e ffffff',
    'OREGST':'dc4405 101013', 'RICEXX':'00205b c1c6c8', 'SDSTAT':'a6192e 101013',
    'SANJOS':'0055a2 e5a823', 'SMISSI':'101013 ffab00', 'ULLAFY':'ce181e ffffff',
    'TCUXXX':'502989 b2b4b3', 'TEMPLE':'9d2235 ffffff', 'TOLEDO':'003e7e ffcb05',
    'TULANE':'006747 418fde', 'TULSAX':'002d72 c5b783', 'UABXXX':'006341 b9975b',
    'UCONNX':'000e2f ffffff', 'UNLVXX':'cf0a2c b1b3b3', 'UTAHST':'00263a b1b3b3',
    'UTEPXX':'041e42 ff8200', 'WASHST':'981e32 a5acaf', 'WMICHI':'6c4023 ffc72c',
    'WYOMIN':'492f24 ffc425', 'TROYST':'8a2432 b1b3b3', 'WKENTU':'c60c30 ffffff',
    'FAUXXX':'003366 cc0000', 'FIUXXX':'081e3f b6862c', 'JMADIS':'450084 cbb677',
}


def sideline_colors(code):
    if code in KITS:
        primary, accent, shell = KITS[code][:3]
        colors = dict(p=primary, a=accent, w='f8f9fb', k='101013')
        pants = TROUSERS.get(code, ('w', ''))[0]
        return [primary, accent, colors.get(shell, shell), colors.get(pants, pants)]
    if code in SCHOOLS:
        return list(SCHOOLS[code])
    if code in CAPS:
        return CAPS[code].split()


FEATURED_LEGS = {'ALBAMA', 'MICHIG', 'NEBRAS', 'NOTDAM', 'OHIOST', 'OKLAHO',
                 'TEXASX', 'USCXXX', 'WASHIN'}

# Color and side panels for the remaining featured cuts. Each tuple is
# (fabric, stripe colors, stripe widths). A blank color leaves a fabric gap.
# Several schools share the same source between both jersey selections.
def featured_leg_style(code, home):
    primary, accent = SCHOOLS[code]
    white = 'f8f9fb'
    if code in ('ALBAMA', 'NEBRAS', 'OKLAHO', 'USCXXX'):
        road_red = code == 'NEBRAS' and not home
        fabric = primary if road_red else accent if code == 'USCXXX' else white
        stripe = white if road_red else primary
        return fabric, (stripe, None, stripe), (7, 9, 7)
    if code == 'OHIOST':
        return accent, ('141414', white, primary, white, '141414'), (5, 4, 12, 4, 5)
    if code == 'WASHIN':
        if home:
            return accent, (primary, white, primary), (5, 12, 5)
        return primary, (), ()
    if code == 'TEXASX':
        return white, (), ()
    if code in ('NOTDAM', 'MICHIG'):
        return accent, (), ()
    raise ValueError('No featured leg style for '+code)


# Approximate color blocks in helmet, home shirt, home pants, road shirt
# and road pants order. Shared equipment changes are applied in the guide.
FEATURED = {
    'ALBAMA': 'ppwww', 'CLEMSO': 'pppww', 'FLORST': 'appwp',
    'GEORGA': 'ppsws', 'GATECH': 'gccww', 'KENTUC': 'wppwp',
    'LOUISV': 'wpwwp', 'LSUXXX': 'awapa', 'MIAMFL': 'wowwp',
    'MICHIG': 'ppawa', 'MISSST': 'ppwww', 'NEBRAS': 'wpwwp',
    'NCAROL': 'ppwww', 'NOTDAM': 'apawa', 'OHIOST': 'spsws',
    'OKLAHO': 'ppwww', 'OLEMIS': 'ppsws', 'OREGON': 'ppkwp',
    'PENNST': 'wpwww', 'TCUXXX': 'hpkww', 'TENNES': 'wpwww',
    'TEXASX': 'wpwww', 'UCFXXX': 'kkkwk', 'USCXXX': 'ppawa',
    'USFXXX': 'appwp', 'WASHIN': 'apawp', 'JMADIS': 'apawa',
}


def uniform_blocks(code):
    colors = sideline_colors(code)
    if code in KITS:
        primary, _, helmet, pants = colors
        return [helmet, primary, pants, 'f8f9fb', pants]
    if code in FEATURED:
        key = dict(p=colors[0], a=colors[1], w='f8f9fb', s='c1c4c7',
                   k='101013', g='d0b573', c='393b40', h='20132d', o='ed4923')
        blocks = [key[k] for k in FEATURED[code]]
        if code in FEATURED_LEGS:
            blocks[2] = featured_leg_style(code, True)[0]
            blocks[4] = featured_leg_style(code, False)[0]
        return blocks
