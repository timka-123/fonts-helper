"""Map a font's character coverage onto human-meaningful writing systems."""

from __future__ import annotations

# Representative probe characters per writing system. A font "supports" a
# system when it covers a sufficient share of that system's probes, which is
# far more reliable than testing a single codepoint.
SCRIPT_PROBES: dict[str, str] = {
    "Latin": "AaBbGgQqRrZzfijm",
    "Cyrillic": "АаБбГгДдЖжЗзИиЛлФфЩщЫыЮюЯя",
    "Greek": "ΑαΒβΓγΔδΘθΛλΞξΠπΣσΦφΨψΩω",
    "Arabic": "ابتثجحخدذرزسشصضطظعغفقكلمنهوي",
    "Hebrew": "אבגדהוזחטיכלמנסעפצקרשת",
    "Devanagari": "अआइईउऊएऐओऔकखगघचछजझटठडढतथदधनपफबभमयरलवशषसह",
    "Bengali": "অআইঈউঊএঐওঔকখগঘচছজঝটঠডঢতথদধনপফবভমযরলশষসহ",
    "Tamil": "அஆஇஈஉஊஎஏஐஒஓஔகஙசஞடணதநபமயரலவழளறன",
    "Telugu": "అఆఇఈఉఊఎఏఐఒఓఔకఖగఘచఛజఝటఠడఢతథదధనపఫబభమయరలవశషసహ",
    "Kannada": "ಅಆಇಈಉಊಎಏಐಒಓಔಕಖಗಘಚಛಜಝಟಠಡಢತಥದಧನಪಫಬಭಮಯರಲವಶಷಸಹ",
    "Malayalam": "അആഇഈഉഊഎഏഐഒഓഔകഖഗഘചഛജഝടഠഡഢതഥദധനപഫബഭമയരലവശഷസഹ",
    "Gujarati": "અઆઇઈઉઊએઐઓઔકખગઘચછજઝટઠડઢતથદધનપફબભમયરલવશષસહ",
    "Gurmukhi": "ਅਆਇਈਉਊਏਐਓਔਕਖਗਘਚਛਜਝਟਠਡਢਤਥਦਧਨਪਫਬਭਮਯਰਲਵਸਹ",
    "Thai": "กขคงจฉชซญดตถทนบปผพฟมยรลวสหอฮ",
    "Lao": "ກຂຄງຈຊຍດຕຖທນບປຜພຟມຢຣລວສຫອຮ",
    "Khmer": "កខគឃងចឆជឈញដឌណតថទធនបផពភមយរលវសហឡអ",
    "Myanmar": "ကခဂဃငစဆဇဉညဋဌဍဎဏတထဒဓနပဖဗဘမယရလဝသဟဠအ",
    "Georgian": "აბგდევზთიკლმნოპჟრსტუფქღყშჩცძწჭხჯჰ",
    "Armenian": "աբգդեզէըթժիլխծկհձղճմյնշոչպջռսվտրցւփքօֆ",
    "Ethiopic": "ሀለሐመሠረሰሸቀበተቸኀነኘአከኸወዐዘዠየደጀገጠጨጰጸፀፈፐ",
    "Cherokee": "ᎠᎡᎢᎣᎤᎥᎦᎧᎨᎩᎪᎫᎬᎭᎮᎯᎰᎱᎲᎳᎴᎵᎶᎷᎸᎹ",
    "Hangul": "가나다라마바사아자차카타파하각난닫람맘밥솟",
    "Hiragana": "あいうえおかきくけこさしすせそたちつてとなにぬねのはひふへほ",
    "Katakana": "アイウエオカキクケコサシスセソタチツテトナニヌネノハヒフヘホ",
    "Han": "一二三四五六七八九十百千万人日月火水木金土山川田中大小上下",
    "Braille": "⠁⠃⠉⠙⠑⠋⠛⠓⠊⠚⠅⠇⠍⠝⠕⠏",
    "Runic": "ᚠᚢᚦᚨᚱᚲᚷᚹᚺᚾᛁᛃᛈᛇᛉᛊᛏᛒᛖᛗᛚᛜᛞᛟ",
    "Coptic": "ⲀⲂⲄⲆⲈⲊⲌⲎⲐⲒⲔⲖⲘⲚⲜⲞⲠⲢⲤⲦⲨⲪⲬⲮⲰ",
    "Syriac": "ܐܒܓܕܗܘܙܚܛܝܟܠܡܢܣܥܦܨܩܪܫܬ",
    "Thaana": "ހށނރބޅކއވމފދތލގޏސޑޒޓޔޕޖޗ",
    "Sinhala": "අආඇඈඉඊඋඌඑඒඓඔඕකඛගඝඞචඡජඣටඨඩඪණතථදධනපඵබභමයරලවශෂසහ",
    "Tibetan": "ཀཁགངཅཆཇཉཏཐདནཔཕབམཙཚཛཝཞཟའཡརལཤསཧཨ",
    "Mongolian": "ᠠᠡᠢᠣᠤᠥᠦᠧᠨᠩᠪᠫᠬᠭᠮᠯᠰᠱᠲᠳᠴᠵᠶᠷ",
}

# Fonts covering these are useful for maths/technical setting.
FEATURE_PROBES: dict[str, str] = {
    "Math symbols": "∀∂∃∅∇∈∉∏∑−∕∗∘√∝∞∠∧∨∩∪∫∴≅≈≠≡≤≥⊂⊃⊆⊇⊕⊗⊥",
    "Arrows": "←↑→↓↔↕↖↗↘↙⇐⇑⇒⇓⇔⇕",
    "Box drawing": "─│┌┐└┘├┤┬┴┼═║╔╗╚╝╠╣╦╩╬",
    "Currency": "¢£¤¥₠₡₢₣₤₥₦₧₨₩₪₫€₭₮₯₰₱₲₳₴₵₹₺₽",
    "Emoji": "☀☁☂☃★☆☎☑☕☞☺♀♂♠♣♥♦♪♫✁✂✈✉✌✎✓✔✖✝✡✳❄❤",
    "Powerline": "",
}

# A script counts as covered at this share of its probe characters.
COVERAGE_THRESHOLD = 0.8
# Feature sets are sparser by nature, so they use a lower bar.
FEATURE_THRESHOLD = 0.6

# Scripts whose presence alone does not make a font "CJK"; used for grouping.
CJK = {"Han", "Hiragana", "Katakana", "Hangul"}


def _covered(cmap: set[int], probes: str, threshold: float) -> bool:
    chars = {ord(c) for c in probes}
    if not chars:
        return False
    hits = sum(1 for c in chars if c in cmap)
    return hits / len(chars) >= threshold


def detect_scripts(codepoints: set[int]) -> list[str]:
    """Return the writing systems and feature sets a cmap covers."""
    found = [
        name
        for name, probes in SCRIPT_PROBES.items()
        if _covered(codepoints, probes, COVERAGE_THRESHOLD)
    ]
    found += [
        name
        for name, probes in FEATURE_PROBES.items()
        if _covered(codepoints, probes, FEATURE_THRESHOLD)
    ]
    return found


def all_script_names() -> list[str]:
    return list(SCRIPT_PROBES) + list(FEATURE_PROBES)
