#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
아이돌 움짤 자동 게시 (kgirls.net → 누드티비 유머게시판, 2026-10-18 제프)
- 원본: kgirls 마이너갤·볼거리(새 글 많음) → kkzz.kr 움짤 공작소 → kgirls 그냥 움짤·입덕짤·그냥 은꼴(지난 글 재고)
- 움짤(mp4)·사진은 원본 주소 그대로 링크 걸기(<video>/<img>). 누드티비 업로드는 GIF를 멈춘 사진으로 바꿔서 안 씀
- 어드민 API로 작성(로그인 영상특파원 구미호), 글쓴이는 nicknames.json 100개 중 랜덤
- 제목은 원글 제목 그대로
- 하루 20~30개(날마다 랜덤 개수), 24시간 랜덤 시각
- 걸러내기: 제목에 신체 부위를 집는 단어가 있으면 건너뜀 / 미성년 멤버가 있는 그룹·멤버면 건너뜀 /
           제목에 성인 멤버만 있는 그룹·멤버 이름이 없으면(누군지 확실하지 않으면) 건너뜀
- 같은 원글·같은 제목은 다시 안 올림 (posted.json)
- 토큰·비밀번호는 화면/로그에 절대 출력하지 않음

실행: python3 umzzal_post.py            (미리보기: 다음에 올릴 글 5개와 오늘 예정 시각)
      python3 umzzal_post.py --submit   (지금 바로 1개 등록)
      python3 umzzal_post.py --auto     (서버용: 예정 시각이 지난 만큼 등록, 한 번에 최대 4개)
"""
import datetime, html, json, os, random, re, sys, time
from zoneinfo import ZoneInfo
import requests

HERE = os.path.dirname(os.path.abspath(__file__))
POSTED = os.path.join(HERE, "posted.json")
SCHEDULE = os.path.join(HERE, "schedule.json")
NICKS = os.path.join(HERE, "nicknames.json")

API = "https://nudetv-v2-admin-backend.onrender.com/api/admin"
PUBLIC = "https://nudetv-v2-backend.onrender.com/api/bulletin-board"
CRED = os.path.expanduser("~/.config/jeff/nudetv_admin")
ADMIN_NICK = "영상특파원 구미호"
BOARD = "humor"
PER_DAY = (8, 12)   # 2026-12-16 제프: 15개는 너무 티남 → 날마다 8~12개 랜덤 (다음 날짜 일정부터)
MAX_PER_RUN = 4

# 새 사이트(리뉴얼, 2026-11-03): 옛 사이트 게시는 그대로 두고 새 사이트에도 덧붙임. 열쇠는 환경변수 NUDE_NEW_KEY 또는 ~/.config/jeff/nude_new_key_umzzal.txt (내용 출력 금지)
NEW_SITE = os.environ.get("NUDE_NEW_SITE") or "https://bulltv24.com"
# 2026-11-24 제프: 옛 누드티비 서버(nudetv-v2-*.onrender.com)가 Service Suspended(정지) → 옛 사이트는 건너뛰고 황소티비에만 올림.
# 옛 사이트가 살아나서 다시 같이 올리려면 아래를 True 로 (또는 환경변수 UMZZAL_OLD_SITE=1)
OLD_SITE = os.environ.get("UMZZAL_OLD_SITE", "0") == "1"
NEW_BOARD = "adult"                                            # 후방주의 +19
NEW_VISIBLE = os.environ.get("NUDE_NEW_VISIBLE", "1") != "0"   # 2026-11-03 제프 지시로 공개가 기본. 숨김으로 올리려면 NUDE_NEW_VISIBLE=0
NEW_PREFIX = os.environ.get("NUDE_NEW_PREFIX") or "umzzal-"    # sourceKey 앞머리(같은 키는 중복 안 생김)

SITE = "https://www.kgirls.net"
KKZZ = "https://kkzz.kr"
ISSUYA = "https://www.issuya.com"
HEYE = "https://heye.kr"   # 2026-10-30: idol 게시판의 [사진] 글만(사진은 받아서 누드티비에 업로드). hawk1 등 영상 게시판은 영상이 heye 서버라 못 씀
PILLSU = "https://pillsu.co.kr"   # 2026-10-30 제프: 필터 최대한 완화해서 쓸 수 있는 건 모두. 사타구니(crotch) 게시판은 제외
# 2026-11-22 제프가 찾아 준 새 원본 (점검: 2쪽 이후 링크 모양·외부 재생·본문 칸·후보 개수 확인함)
ZZALBOX = "https://zzalbox.com"                 # 아이돌만, 하루 약 20개, 영상 cdn.zzalbox.com (글 번호는 문자열 uuid)
JJALARC = "https://xn--ov3b15kt6avuq8gjuj.com"  # 움짤아카이브 celebrity 분류만(bj 분류 사용 금지), 하루 약 8개, 글 번호 uuid
POPI = "https://popi.io"                        # idol 게시판만(streamer·subtlesexy는 BJ·이름 없는 글이라 금지), 하루 약 3개
MKREV = "https://mkrevolution.net"              # 9-14 이후 새 글 없음 → 옛 글 예비용. 워드프레스 공개 글 목록(한국어 797)
GGARZZAK = "https://www.ggarzzak.com"           # 연예인 움짤(gif) 게시판, 10-20 이후 새 글 없음 → 옛 글 예비용. 자체 사진은 외부 링크 막힘
YGOSU = "https://ygosu.com"                    # 연예인(stars) 게시판, 하루 약 25개. 영상만 씀(사진은 avif라 옛 사이트 업로드가 안 될 수 있음). 분류 없는 글(그라비아·해외 모델)은 뺌
INVEN = "https://www.inven.co.kr/board/webzine/2097"   # 오픈이슈갤러리 '연예' 분류. 사진만 씀(영상은 다른 사이트에서 링크하면 403, 사진은 받아서 다시 올리므로 괜찮음)
ETOLAND = "https://etoland.co.kr"               # 연예인 게시판(star02). 사진만 씀(이유는 인벤과 같음), 하루 약 300개
NOREF_HOSTS = ("inven.co.kr", "etoland.co.kr")  # 다른 사이트에서 링크하면 막히는 곳 → 다시 올리기에 실패하면 원래 주소를 쓰지 않고 뺌
# 앞에서부터 우선 (kkzz = kkzz.kr 움짤 공작소, issuya = 이슈야 연예 갤러리)
SOURCES = ["kkzz", "zzalbox", "jjalarc", "ygosu", "popi-idol", "etoland", "inven", "mkrev", "ggarzzak", "pillsu-hip", "pillsu-thigh", "pillsu-underhip", "pillsu-armpit", "pillsu-chest", "heye-uesrup", "heye-idol", "issuya", "mgall", "issue", "kgif", "stars", "ggor"]   # 2026-10-22: kgirls 영상 차단으로 이슈야·kkzz 먼저
MAX_PAGE = 40   # kkzz는 653쪽까지 있음 (2026-10-30 15→40)
UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 Chrome/120 Safari/537.36"

# 노출을 노린 표현만 건너뜀 (옷차림·스타일 단어는 통과, 2026-10-18 제프: 느슨하게)
# 엉덩이·골반·가슴·겨드랑이·내전근 같은 일상 부위 이름은 통과 (2026-10-19 제프: 한국어는 다 '엉덩이'라 함)
# 노출·젖·출렁·쩍벌·빼꼼·ㅗㅜㅑ도 통과 (2026-10-19 제프: 필터가 많으면 올릴 글이 없음)
# 제목에 있으면 무조건 제외 (2026-10-28 제프 확정: 엉밑·가슴골·브라·언더붑·속옷은 제목을 순하게 바꿔서 올리고, 아래 말은 계속 제외)
# 참고: '노출'은 10-19에 풀어 뒀던 말인데 10-28 기준을 정하며 제외로 되돌림
BAD_WORDS = ["팬티", "Y존", "y존", "업스커트", "노출"]
# 미성년(2008년 이후 출생) 멤버가 있는 그룹·멤버, 촬영 당시 미성년이었을 수 있는 멤버 → 건너뜀
MINOR = ["아일릿", "ILLIT", "하츠투하츠", "Hearts2Hearts",
         "이즈나", "izna", "미야오", "MEOVV", "유니스", "UNIS", "영파씨", "YOUNG POSSE",
         "이서", "혜인", "키비츠", "앳하트", "AtHeart", "오드유스", "ODD YOUTH"]
# 성인·미성년이 섞인 그룹: 그룹 전체를 막지 않고 '성인 멤버 이름이 있고 미성년 멤버 이름이 없을 때만' 통과 (2026-10-28 제프가 멤버 나이 확인,
# Claude가 출생연도 자료로 교차 확인). 성인 = 2007년생 이전(한국 청소년보호법: 만 19세가 되는 해부터). 그룹 이름만 있고 멤버를 모르면 제외.
#   KiiiKiii: 키야(2010)만 미성년 / BABYMONSTER: 로라(2008)·치키타(2009) 미성년 / tripleS(확인한 20명): 연지(2008)·주빈(2009) 미성년
#   피프티피프티는 아테나(2007-03)만 성인으로 확인해서 ADULT에 아테나만 추가
PARTIAL_GROUPS = [
    (["키키", "KiiiKiii"], ["이솔", "리솔", "지유", "수이", "하음", "Leesol", "Jiyu", "Sui", "Haum"], ["키야", "Kya"]),
    (["베이비몬스터", "베몬", "BABYMONSTER"],
     ["루카", "파리타", "아사", "아현", "라미", "하람", "Ruka", "Pharita", "Asa", "Ahyeon", "Rami"],
     ["로라", "치키타", "Rora", "Chiquita"]),
    (["트리플에스", "tripleS"],
     ["김채연", "김유연", "윤서연", "이지우", "정혜린", "김수민", "김나경", "공유빈", "카에데", "서다현", "코토네", "박소현",
      "신위", "마유", "정하연", "시온", "니엔", "채연", "유연", "서연", "혜린", "수민", "나경", "유빈", "다현", "소현", "하연",
      "Lynn", "Kaede", "Kotone", "Mayu", "Shion", "Nien", "Xinyu", "Seoyeon", "Yooyeon", "Hyerin"],
     ["연지", "주빈", "Yeonji", "Joobin"]),
]
# 성인 멤버만 있는 그룹·멤버 (제목에 하나는 있어야 올림)
ADULT = ["블랙핑크", "로제", "지수", "제니", "리사", "트와이스", "나연", "정연", "모모", "사나", "지효", "미나", "다현",
         "채영", "쯔위", "레드벨벳", "아이린", "슬기", "웬디", "조이", "예리", "아이브", "안유진", "장원영", "리즈",
         "에스파", "카리나", "윈터", "지젤", "닝닝", "르세라핌", "사쿠라", "김채원", "허윤진", "카즈하", "은채",
         "민지", "하니", "다니엘", "해린", "있지", "예지", "리아", "류진", "채령", "엔믹스", "해원", "릴리", "설윤",
         "규진", "아이들", "미연", "민니", "소연", "우기", "슈화", "오마이걸", "효정", "유아", "승희", "유빈", "아린",
         "프로미스나인", "백지헌", "이채영", "이나경", "송하영", "박지원", "노지선", "케플러", "다연", "김채현",
         "최유진", "샤오팅", "히카루", "빌리", "츠키", "시윤", "문수아", "키스오브라이프", "키오프", "쥴리", "나띠",
         "스테이씨", "세은", "아이사", "재이", "우주소녀", "권은비", "전소미", "청하", "아이유", "태연", "윤아",
         "소녀시대", "마마무", "화사", "솔라", "문별", "휘인", "에이핑크", "비비", "이주은", "안지현", "설현", "AOA", "윤보미", "하이키", "브브걸", "브레이브걸스",
         # 성인 확인된 이름 추가 (2026-10-18)
         "라잇썸", "히나", "김민주", "남규리", "이세희", "김소현", "이나경", "아이칠린", "이다혜", "김한나",
         "수지", "한소희", "김유정", "고윤정", "김지원", "신세경", "박보영", "선미", "현아", "효린", "씨스타",
         "티아라", "에일리", "EXID", "솔지", "혜린", "걸스데이", "혜리", "설리", "크리스탈", "드림캐쳐",
         "위키미키", "최유정", "김도연", "이달의소녀", "츄", "희진", "하슬", "로켓펀치", "체리블렛",
         # 성인이 확실한 이름 추가 (2026-10-28 제프: 이름 목록 늘려). 헷갈리는 이름(피프티피프티 아테나 등 나이 불확실, 유나·가을처럼 흔한 말)은 뺌
         "ITZY", "최예나", "김연아", "김세정", "손예진", "이다희", "채수빈", "아나운서", "치어리더", "aoa", "은하신비엄지",
         "효민", "지헌", "원영", "하지원", "조다정", "여자친구 소원", "캣츠아이 메간",
         "아테나"]   # 피프티피프티 아테나: 2007-03생(2026년 성인), 제프 확인 + 출생연도 자료 일치 (2026-10-28)


def now():
    return datetime.datetime.now(ZoneInfo("Asia/Seoul")).replace(tzinfo=None)


def load(path, default):
    try:
        return json.load(open(path, encoding="utf-8"))
    except Exception:
        return default


def save(path, data):
    json.dump(data, open(path, "w", encoding="utf-8"), ensure_ascii=False, indent=2)


def get(url):
    # 서버(GitHub) IP가 간헐적으로 403 차단되므로 몇 번 쉬었다 다시 시도 (2026-10-30)
    for wait in (5, 15, 30, 0):
        r = requests.get(url, headers={"User-Agent": UA}, timeout=60)
        if r.status_code not in (403, 429, 503) or not wait:
            break
        time.sleep(wait)
    r.raise_for_status()
    return r.text


def _norm(t):
    """같은 제목인지 볼 때: 공백·끝의 '움짤'을 무시 (2026-11-30: zzalbox 서로 다른 글 두 개가 '…휘서'/'…휘서 움짤'이라 둘 다 올라간 일)"""
    return re.sub(r"\s+", "", re.sub(r"움짤\s*$", "", (t or "").strip()))


def judge(title):
    """올려도 되면 None, 아니면 건너뛰는 이유"""
    t = title.replace("키스오브라이프", "키오프")   # '오브라이프' 속 '브라'가 걸리지 않게
    t = t.replace("브라톱", "톱")   # 브라톱은 옷차림이라 통과
    for w in BAD_WORDS:
        if w in t:
            return f"신체 부위 단어 '{w}'"
    known_adult = False
    for groups, adults, minors in PARTIAL_GROUPS:
        g = next((x for x in groups if x in t), None)
        if g:
            bad = next((m for m in minors if m in t), None)
            if bad:
                return f"미성년 멤버 '{bad}'"
            if not any(a in t for a in adults):
                return f"그룹만 있고 멤버를 모름 '{g}'"
            known_adult = True
    for w in MINOR:
        # '이서'는 '가까이서'처럼 다른 말 속에 들어가므로 따로 쓰였을 때만
        hit = re.search(r"(^|[\s\[(])이서($|[\s\])])", t) if w == "이서" else (w in t)
        if hit:
            return f"미성년 멤버 가능 '{w}'"
    if not known_adult and not any(w in title for w in ADULT):
        return "누군지 확실하지 않음"
    return None


# ── 제목 순하게 바꾸기 (2026-10-28 제프 확정) ──
# 대표 이미지를 직접 확인해 보니 이런 말이 든 글의 내용은 대부분 무대·행사 장면이라, 건너뛰지 않고 올리되
# 그 말을 빼고 '이름 + 순한 말'로 제목을 다시 지음. 이름을 못 찾으면 건너뜀.
_SOFT_RE = re.compile(r"엉밑|슴골|언더붑|속옷|브라")
_NEUTRAL_TPL = ["오늘자 {n}", "{n} 근황", "{n} 레전드", "{n} 비주얼", "{n} 분위기", "{n} 오늘자 모습"]


def _soft_norm(s):
    return s.replace("키스오브라이프", "키오프").replace("브라톱", "톱")   # judge()와 같은 예외


def has_soft(title):
    return bool(_SOFT_RE.search(_soft_norm(title)))


def soften_title(title, recent_tpl=()):
    """(순한 제목, 틀 번호). 이름 토큰을 못 찾으면 (None, None)"""
    names = [k for k in title.split() if _is_name_token(k) and not _SOFT_RE.search(_soft_norm(k))]
    if not names:
        return None, None
    options = list(range(len(_NEUTRAL_TPL)))
    fresh = [i for i in options if 100 + i not in recent_tpl] or options
    i = random.choice(fresh)
    return _NEUTRAL_TPL[i].format(n=" ".join(names)), 100 + i


# ── 검색 노출용 제목 (2026-12-16 제프: 구글이 싫어할 몸매·노출 표현은 제목에 안 씀. 예: 엉벅지) ──
# 원제에 아래 말이 하나라도 있으면 원제를 버리고 '이름 + 상황'으로 새로 지음
_RISKY_RE = re.compile(   # 특정 신체 부위·노골적인 말만. 핫팬츠·섹시·시스루·비키니·의상 같은 말은 괜찮음 (2026-12-16 제프)
    r"가슴|슴골|윗슴|슴부|골반|엉덩|엉밑|엉벅|애플힙|힙라인|뒤태|뒷태|허벅|벅지|하체|볼륨|꼭지|겨드|배꼽|맨살|속살|개미허리|허리라인|잘록|기립근|복근|"
    r"노출|속바지|속옷|팬티|브라|언더붑|야드|Y존|y존|업스커트|쩍벌|출렁|바운스|가슴털|은꼴|꼴릿|후방|묵직|탱탱|찰진|봉긋|풍만|교복")
# 원제에 있으면 살려 쓰는 상황 말
_CONTEXT = ["콘서트", "직캠", "무대", "출근길", "퇴근길", "공항패션", "팬사인회", "팬미팅", "시구", "화보", "셀카", "인스타",
            "리허설", "응원", "시상식", "포토월", "라이브", "라방", "챌린지", "안무", "뮤직뱅크", "음악방송", "페스티벌", "워터밤", "대학 축제", "출국", "입국"]
# 원제에 있는 동작을 '이름 + 동작'으로 살림 (2026-12-16 제프: 어느 아이돌 누구의 어떤 동작 식). 원제에 없는 동작은 지어내지 않음
_ACTIONS = [(r"윙크", "윙크하는 순간"), (r"손하트|볼하트", "하트 보내는 순간"), (r"웃|미소", "환하게 웃는 모습"),
            (r"시구", "시구하는 모습"), (r"응원", "응원하는 모습"), (r"안무|춤|댄스|흔드|털기|바운스", "춤추는 모습"),
            (r"노래|열창", "노래하는 모습"), (r"인사", "인사하는 모습"), (r"뒤돌", "뒤돌아보는 순간"), (r"걷|워킹|런웨이", "걸어가는 모습"),
            (r"포즈", "포즈 취하는 모습"), (r"앉", "앉아 있는 모습"), (r"셀카|거울", "셀카 찍는 모습"), (r"먹", "맛있게 먹는 모습"),
            (r"복싱|운동|필라테스|헬스|요가|피트니스", "운동하는 모습"), (r"사인", "사인해 주는 모습"), (r"달리|러닝|질주", "달리는 모습"),
            (r"수영|물놀이", "물놀이하는 모습"), (r"콘서트|공연|무대", "무대 선보이는 모습")]
_SAFE_ACT_TPL = ["{n} {a}", "오늘자 {n} {a}", "{n}, {a}"]
_SAFE_TPL = ["{n} 근황", "{n} 비주얼", "{n} 분위기", "오늘자 {n}", "{n} 오늘자 모습", "{n} 레전드", "{n} 미모", "{n} 최근 모습",
             "{n} 보셨나요?", "{n} 직찍", "{n} 순간 포착", "여전히 예쁜 {n}", "오늘의 {n}", "{n} 화제의 장면", "{n} 모음", "분위기 좋은 {n}"]
_SAFE_CTX_TPL = ["{n} {c}", "{n} {c} 현장", "{n} {c} 모습", "오늘자 {n} {c}", "{n} {c} 비주얼", "{n} {c} 분위기"]
_ROLE_WORDS = ("치어리더", "아나운서")
# 멤버 이름만 있을 때 앞에 붙일 그룹 (헷갈리는 이름은 뺌: 지수·민지·유아·채영·조이·레이 등)
_GROUP_OF = {g: ms.split() for g, ms in {
    "블랙핑크": "로제 제니 리사", "트와이스": "나연 정연 모모 사나 지효 다현 쯔위", "레드벨벳": "아이린 슬기 웬디",
    "아이브": "안유진 장원영 리즈 원영", "에스파": "카리나 윈터 지젤 닝닝", "르세라핌": "사쿠라 김채원 허윤진 카즈하 은채",
    "있지": "예지 리아 류진 채령 유나", "ITZY": "", "엔믹스": "해원 오해원 릴리 설윤 규진", "아이들": "미연 민니 소연 우기 슈화",
    "프로미스나인": "백지헌 이채영 이나경 송하영 박지원 노지선 지헌", "트리플에스": "김채연 정하연 공유빈 김유연 윤서연 김나경 서다현 곽연지",
    "베이비몬스터": "아현 아사 루카 파리타", "하이키": "리이나 휘서 옐", "라잇썸": "초원 나영", "케플러": "김다연 김채현 최유진 샤오팅 히카루",
    "스테이씨": "시은 아이사 세은", "키스오브라이프": "쥴리 나띠", "빌리": "츠키"}.items()}
# 제목에서 이름으로만 살려 쓰는 말 (성인 판정은 judge가 ADULT·그룹으로 따로 함)
_TITLE_NAMES = ["리이나", "휘서", "서이", "옐", "초원", "나영", "화연", "상아", "주현", "오해원", "배이", "지우", "정은지", "손나은", "박초롱",
                "시은", "수민", "윤", "아사", "아현", "루카", "파리타", "낸시", "연우", "주이", "유나", "가을", "레이", "이서현",
                "김채연", "정하연", "공유빈", "김유연", "윤서연", "김나경", "서다현", "곽연지", "오효정", "유세빈", "이호은", "김도아", "천소윤"]


def is_risky(title):
    return bool(_RISKY_RE.search(_soft_norm(title).replace("키스오브라이프", "키오프")))


def _names_in(title):
    """제목에 있는 성인 이름·그룹 이름(조사 떼고). '○○ 치어리더'처럼 직업 앞의 이름도 같이"""
    out = []
    toks = re.sub(r"[()\[\]·,.:\"'!?~…&+/]", " ", title).split()
    for i, k in enumerate(toks):
        known = _ADULT_SET | set(_TITLE_NAMES)
        k2 = k if k in known else re.sub(r"(의|이|가|은|는|도|와|과|랑)$", "", k)
        if k2 in _ROLE_WORDS:
            prev = toks[i - 1] if i else ""
            if re.fullmatch(r"[가-힣]{2,4}", prev) and not is_risky(prev) and prev not in out and prev not in _CONTEXT:
                out.append(prev)
            if out:
                out.append(k2)
        elif k2 in known and k2 not in out:
            out.append(k2)
    out = out[:4]
    if len(out) == 1:   # 멤버 이름만 있으면 '그룹 멤버'로
        g = next((g for g, ms in _GROUP_OF.items() if out[0] in ms), None)
        if g and not (g == "있지" and "ITZY" in title):
            out = [g, out[0]]
    return out


def clean_title(orig):
    """걸리는 단어만 빼고 나머지는 살림. 예: '시구하는 하이키 휘서 개미허리 기립근' → '시구하는 하이키 휘서'.
    빼고 나서 '떨리는'처럼 꾸밀 말이 없어진 말도 같이 뺌. 이름이 안 남으면 None"""
    keep = []
    for tok in orig.split():
        if _RISKY_RE.search(_soft_norm(tok).replace("키스오브라이프", "키오프")):
            while keep and not _names_in(keep[-1]) and not _is_np(keep[-1]):
                keep.pop()
            continue
        keep.append(tok)
    t = " ".join(keep).strip(" ,·-/&+")
    return t if t and _names_in(t) else None


def safe_title(orig, used_norm, recent_tpl=()):
    """(이름+상황 제목, 틀 번호). 이름을 못 찾으면 (None, None). 이미 쓴 제목은 피함"""
    names = _names_in(orig)
    if not names:
        return None, None
    n = " ".join(names)
    ctx = [c for c in _CONTEXT if c in orig and c not in n]
    pools = []
    act = next((ph for pat, ph in _ACTIONS if re.search(pat, orig)), None)
    if act:
        pools.append([(400 + i, f.format(n=n, a=act)) for i, f in enumerate(_SAFE_ACT_TPL)])
    if ctx:
        pools.append([(300 + i, f.format(n=n, c=ctx[0])) for i, f in enumerate(_SAFE_CTX_TPL)])
    pools.append([(200, n)])   # 2026-12-16 제프: 그냥 '그룹 이름 + 멤버 이름'
    pools.append([(201 + i, f.format(n=n)) for i, f in enumerate(_SAFE_TPL)])
    for pool in pools:
        free = [(i, t) for i, t in pool if _norm(t) not in used_norm]
        if free:
            fresh = [x for x in free if x[0] not in recent_tpl] or free
            i, t = random.choice(fresh)
            return t, i
    d = now()
    base = f"{n} {d.month}월 {d.day}일 근황"
    t, k = base, 2
    while _norm(t) in used_norm:
        t, k = f"{base} {k}", k + 1
    return t, 399


# ── 제목 다듬기 (2026-10-28 제프: kkzz 제목이 전부 '…움짤'로 끝나 획일적 → '움짤'을 빼고 말투를 돌려 씀) ──
# 서버에는 Claude가 없어서 '설명 + 이름' 구조를 나눠 아래 틀 중 하나로 다시 짬. 최근에 쓴 틀은 피함.
# kind 'np' = 설명이 명사구일 때만(이름을 앞으로 보내도 말이 되는 경우), 'any' = 항상 가능
_TITLE_TPL = [
    ("any", "{d} {n}"),
    ("any", "오늘자 {d} {n}"),
    ("any", "{d} {n} 근황"),
    ("any", "{d} {n} ㄷㄷ"),
    ("any", "{d} {n} 레전드"),
    ("any", "{d} {n} 보셨나요?"),
    ("np", "{n} {d}"),
    ("np", "{n}의 {d}"),
    ("np", "{n}, {d}"),
    ("np", "[{n}] {d}"),
    ("np", "{n} {d} 레전드"),
    ("np", "오늘자 {n} {d}"),
]
_FLAG_WORDS = ["오늘자", "근황", "레전드", "ㄷㄷ", "보셨나요"]
_ADULT_SET = set(ADULT) | {n for g, a, m in PARTIAL_GROUPS for n in a + g}   # 제목에서 이름 자리로 보는 말(판정은 judge가 이미 함)


def _is_name_token(tok):
    parts = re.sub(r"[()\[\]·,.]", " ", tok).split()
    return any(p in _ADULT_SET for p in parts)


def _is_np(desc):
    """설명이 '~하는/~한'처럼 이름을 꾸미는 말이 아니라 명사구로 끝나는지"""
    ch = desc[-1]
    if "가" <= ch <= "힣":
        if (ord(ch) - 0xAC00) % 28 in (4, 8):   # ㄴ·ㄹ 받침(한·는·할 …)
            return False
        return ch not in "고며서게지데도에로를을과와의"
    return True


def varied_title(title, recent_tpl=()):
    """(새 제목, 쓴 틀 번호). '움짤'로 끝나는 제목만 손봄. 이름을 못 찾거나 구조가 다르면 '움짤'만 뺌"""
    src = title.strip()
    t = re.sub(r"\s*움짤\s*$", "", src).strip()
    if t == src or not t:
        return title, None
    toks = t.split()
    first = next((i for i, k in enumerate(toks) if _is_name_token(k)), None)
    if first is None or first == 0 or not all(_is_name_token(k) for k in toks[first:]):
        return t, None
    d, n = " ".join(toks[:first]), " ".join(toks[first:])
    np_ok = _is_np(d)
    options = [i for i, (kind, fmt) in enumerate(_TITLE_TPL)
               if (kind == "any" or np_ok) and not any(w in fmt and w in t for w in _FLAG_WORDS)]
    fresh = [i for i in options if i not in recent_tpl] or options
    if len(fresh) > 1 and 0 in fresh and random.random() < 0.6:   # 원래 모양 그대로(0번)는 덜 쓰게
        fresh.remove(0)
    i = random.choice(fresh)
    return _TITLE_TPL[i][1].format(d=d, n=n), i


def list_page(board, page):
    """목록 한 쪽의 [(글 번호, 목록 제목 또는 None)] (최신순)"""
    if board == "zzalbox":   # 2쪽부터 링크에 ?page=N 이 붙음
        s = get(ZZALBOX + "/" if page == 1 else f"{ZZALBOX}/?page={page}")
        out = {}
        for no, t in re.findall(r'<a [^>]*href="/post/([0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})(?:\?[^"]*)?"[^>]*>.*?<h3[^>]*>(.*?)</h3>', s, re.S):
            out.setdefault(no, html.unescape(re.sub(r"<[^>]+>", "", t)).strip() or None)
        return list(out.items())   # 사이트가 최신순으로 줌
    if board == "jjalarc":   # 목록 속 JSON-LD(주소·제목)를 읽음. 2쪽부터 링크에 ?from=…&page=N 이 붙음
        s = get(f"{JJALARC}/?view=gallery&category=celebrity" + (f"&page={page}" if page > 1 else ""))
        out = {}
        for j in re.findall(r'<script type="application/ld\+json">(.*?)</script>', s, re.S):
            try:
                d = json.loads(j)
            except Exception:
                continue
            for it in ((d.get("mainEntity") or {}).get("itemListElement") or []) if isinstance(d, dict) else []:
                m = re.search(r"/posts/([0-9a-f-]{36})", it.get("url", ""))
                if m:
                    out.setdefault(m.group(1), html.unescape(it.get("name") or "").strip() or None)
        if not out:
            for no in re.findall(r'href="/posts/([0-9a-f-]{36})(?:\?[^"]*)?"', s):
                out.setdefault(no, None)
        return list(out.items())
    if board == "popi-idol":   # 목록 줄은 class="upper_link" 만(글 화면 아래 붙는 목록과 헷갈리지 않게)
        s = get(f"{POPI}/idol" if page == 1 else f"{POPI}/idol?page={page}")
        out = {}
        for no, t in re.findall(r'<a href="(?:https://popi\.io)?/jjal/(\d+)(?:\?[^"]*)?" title="([^"]*)" class="upper_link"', s):
            out.setdefault(int(no), html.unescape(t).strip() or None)
        return sorted(out.items(), reverse=True)
    if board == "inven":   # 연예 분류, 2쪽 이후도 같은 모양. 공지 줄은 뺌. 약 27쪽 뒤는 빈 쪽
        s = requests.get(INVEN, params={"category": "연예", "p": page}, headers={"User-Agent": UA}, timeout=60).text
        out = {}
        for cls, row in re.findall(r'<tr class="([^"]*)">(.*?)</tr>', s, re.S):
            if "notice" in cls:
                continue
            m = re.search(r'class="subject-link" href="https://www\.inven\.co\.kr/board/webzine/2097/(\d+)[^"]*">(.*?)</a>', row, re.S)
            if m:
                t = re.sub(r'<span class="category">.*?</span>', "", m.group(2), flags=re.S)
                out.setdefault(int(m.group(1)), " ".join(html.unescape(re.sub(r"<[^>]+>", "", t)).split()) or None)
        return sorted(out.items(), reverse=True)
    if board == "etoland":   # 2쪽부터 링크에 ?page=N 이 붙음. 공지 글은 뺌
        s = get(f"{ETOLAND}/b/star02/list?page={page}")
        notice = {int(x) for x in re.findall(r'\\"wrId\\":(\d+),\\"category\\":\\"공지\\"', s)}
        out = {}
        for no, t in re.findall(r'<a class="body-m[^"]*"[^>]*href="/b/star02/view/[^"?#]*?-(\d+)(?:\?page=\d+)?">(.*?)</a>', s, re.S):
            if int(no) not in notice:
                out.setdefault(int(no), html.unescape(re.sub(r"<[^>]+>|<!-- -->", "", t)).strip() or None)
        return sorted(out.items(), reverse=True)
    if board == "ygosu":   # 2쪽부터 링크에 /?page=N 이 붙음. 분류 칸이 빈 글은 그라비아·해외 모델이 많아 뺌
        s = get(f"{YGOSU}/board/stars/?page={page}")
        out = []
        for no, inner in re.findall(r"<td class='tit'[^>]*><a href='/board/stars/(\d+)(?:/\?page=\d+)?'\s*>(.*?)</a>", s, re.S):
            cat = re.search(r"<span class='cat'>(.*?)</span>", inner, re.S)
            if not cat or not re.sub(r"<[^>]+>|[\[\]\s]", "", cat.group(1)):
                continue
            t = re.sub(r"<span class='cat'>.*?</span>", "", inner, flags=re.S)
            t = re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", "", t)).replace("\xa0", " ")).strip()
            out.append((int(no), t or None))
        return out
    if board == "mkrev":   # 한국어 글만(언어 797), 20개씩. 마지막 쪽 다음은 400
        r = requests.get(f"{MKREV}/wp-json/wp/v2/posts", params={"aktheme_lang_tax": 797, "per_page": 20, "page": page, "_fields": "id,title"},
                         headers={"User-Agent": UA}, timeout=60)
        if r.status_code == 400:
            return []
        r.raise_for_status()
        return [(int(p["id"]), html.unescape(p["title"]["rendered"]).strip() or None) for p in r.json()]
    if board == "ggarzzak":   # 2쪽부터 링크에 &page=N 이 붙음
        s = get(f"{GGARZZAK}/bbs/board.php?bo_table=gif" + (f"&page={page}" if page > 1 else ""))
        k = s.find('class="list-container"')
        s = s[k:] if k >= 0 else s
        out = {}
        for no, t in re.findall(r'href="[^"]*bo_table=gif&amp;wr_id=(\d+)[^"]*"\s+class="ellipsis">\s*(.*?)\s*</a>', s, re.S):
            out.setdefault(int(no), html.unescape(re.sub(r"<[^>]+>", "", t)).strip() or None)
        return sorted(out.items(), reverse=True)
    if board == "kkzz":
        s = get(f"{KKZZ}/?mode=list&board_page={page}")
        out = {}
        for no, t in re.findall(r'href="https://kkzz\.kr/\?(?:board_page=\d+&(?:#038|amp);)?vid=(\d+)"[^>]*>(.*?)</a>', s, re.S):  # 2쪽부터는 주소에 board_page가 붙음(2026-10-30, 그전엔 1쪽만 읽었음)
            t = html.unescape(re.sub(r"<[^>]+>", "", t)).strip()
            if t:
                out[int(no)] = t
        return sorted(out.items(), reverse=True)
    if board == "issuya":
        s = get(f"{ISSUYA}/bbs/board.php?bo_table=gallery&page={page}")
        out = {}
        for no, t in re.findall(r'bo_table=gallery&(?:amp;)?wr_id=(\d+)[^"]*"[^>]*>(.*?)</a>', s, re.S):
            t = re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", t))).strip()
            if t and int(no) not in out:
                out[int(no)] = t
        return sorted(out.items(), reverse=True)
    if board.startswith("heye-"):
        bid = board[5:]
        s = get(f"{HEYE}/board/index.html?id={bid}" + (f"&page={page}" if page > 1 else ""))   # 1쪽은 page 없이
        return [(n, None) for n in sorted({int(n) for n in re.findall(rf"id={bid}&no=(\d+)", s)}, reverse=True)]   # 제목은 글을 열어 읽음
    if board.startswith("pillsu-"):
        s = get(f"{PILLSU}/{board[7:]}/?page={page}")
        out = {}
        for no, t in re.findall(r'class="title_link[^>]*idx=(\d+)[^>]*>.*?<span style="cursor:pointer;">(.*?)</span>', s, re.S):
            t = re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", t))).strip()
            if t:
                out[int(no)] = t
        return sorted(out.items(), reverse=True)
    s = get(f"{SITE}/{board}?page={page}")
    return [(n, None) for n in sorted({int(n) for n in re.findall(rf'/{board}/(\d+)["?#]', s)}, reverse=True)]


def div_block(s, marker):
    """marker가 들어 있는 <div>부터 그 div가 닫히는 곳까지 (본문 칸만 잘라내기). 못 찾으면 빈 문자열"""
    a = s.find(marker)
    if a < 0:
        return ""
    i = s.rfind("<div", 0, a)
    depth = 0
    for m in re.finditer(r"<div\b|</div>", s[i:]):
        depth += 1 if m.group(0).startswith("<div") else -1
        if depth == 0:
            return s[i:i + m.end()]
    return s[i:]


HEYE_ONLY = [False]   # 방금 읽은 글에 heye 서버 영상이 있어서 뺐는지 (2026-10-31: 점검 '움짤·사진 없음' 숫자에서 따로 셈)


def _media_from(body, base, skip=()):
    """본문 칸 안의 video·source·img 주소만 (상대 주소는 base를 붙임)"""
    media = []
    for tag, src in re.findall(r'<(video|source|img)\b[^>]*?\bsrc="([^"]+)"', body):
        u = html.unescape(src).strip()
        if u.startswith("//"):
            u = "https:" + u
        elif u.startswith("/"):
            u = base + u
        if any(k in u for k in skip):
            continue
        low = u.split("?")[0].lower()
        if tag in ("video", "source") or low.endswith((".mp4", ".webm")):
            kind = "video"
        elif low.endswith((".jpg", ".jpeg", ".png", ".webp", ".gif")):
            kind = "img"
        else:
            continue
        if (kind, u) not in media:
            media.append((kind, u))
    return media


def read_post_new(board, no, title=None):
    """2026-11-22 추가 원본 5곳"""
    if board == "zzalbox":
        s = get(f"{ZZALBOX}/post/{no}")
        m = re.search(r"<h1[^>]*>(.*?)</h1>", s, re.S)
        t = html.unescape(re.sub(r"<[^>]+>", "", m.group(1))).strip() if m else (title or "")
        a = s.find('data-primary-video="true"')
        if a < 0:
            a = s.find('data-additional-media="true"')
        if a < 0:
            return t, []
        b = s.find('data-additional-media="true"', a)
        e = s.find("</section>", b if b >= 0 else a)
        return t, [x for x in _media_from(s[a:e], ZZALBOX) if not x[1].split("?")[0].endswith("/thumb.jpg")]
    if board == "jjalarc":
        s = get(f"{JJALARC}/posts/{no}")
        m = re.search(r'<meta property="og:title" content="([^"]+)"', s) or re.search(r"<title>(.*?)</title>", s, re.S)
        t = html.unescape(m.group(1)).split(" | ")[0].strip() if m else (title or "")
        # 제목에 이름이 없으면(예: '원영') 글 태그(#장원영)의 이름을 붙여 이름 확인이 되게
        tags = [html.unescape(x).strip() for x in re.findall(r"<span>#(?:<!-- -->)?([^<]+)</span>", s)]
        if judge(t) == "누군지 확실하지 않음":
            for g in tags:
                if g not in t and judge(f"{g} {t}") is None:
                    t = f"{g} {t}"
                    break
        a = s.find('class="post-blocks"')
        e = s.find('<nav class="post-sequence-nav', a)
        body = s[a:e if e > 0 else a + 20000] if a >= 0 else ""
        return t, _media_from(body, JJALARC)
    if board == "popi-idol":
        s = get(f"{POPI}/jjal/{no}")
        m = re.search(r'<div class="board">\s*<h1>(.*?)</h1>', s, re.S)
        t = html.unescape(re.sub(r"<[^>]+>", "", m.group(1))).strip() if m else (title or "")
        m = re.search(r'<div id="post-content">(.*?)<!-- 본문 내용 끝 -->', s, re.S)
        return t, _media_from(m.group(1) if m else "", POPI)
    if board == "inven":   # 사진만
        s = requests.get(f"{INVEN}/{no}", headers={"User-Agent": UA}, timeout=60).text
        m = re.search(r'<div class="articleTitle">\s*<h1>(.*?)</h1>', s, re.S) or re.search(r'<meta property="og:title" content="([^"]*)"', s)
        t = " ".join(html.unescape(re.sub(r"<[^>]+>", "", m.group(1))).split()) if m else (title or "")
        b = re.search(r'<div id="powerbbsContent">(.*?)<!-- =+ End CONTENT', s, re.S)
        imgs = []
        for tag in re.finditer(r"<img\b([^>]*)>", b.group(1) if b else "", re.I):
            u = re.search(r'\bdata-src="([^"]+)"', tag.group(1)) or re.search(r'\bsrc="([^"]+)"', tag.group(1))
            if not u:
                continue
            u = html.unescape(u.group(1)).split("?")[0]
            u = "https:" + u if u.startswith("//") else u
            if "inven.co.kr/upload" in u and "/icon/" not in u and "/thumb/" not in u and re.search(r"\.(jpe?g|png|webp|gif)$", u, re.I):
                if ("img", u) not in imgs:
                    imgs.append(("img", u))
        return t, imgs
    if board == "etoland":   # 사진만. 원본 파일은 data-src, 확장자가 깨진 파일(.jpgtypew…)은 뺌
        s = get(f"{ETOLAND}/b/star02/view/x-{no}")
        m = re.search(r'<meta property="og:title" content="([^"]*)"', s)
        t = re.sub(r"\s*-\s*연예인 게시판$", "", html.unescape(m.group(1))).strip() if m else (title or "")
        imgs = []
        for tag in re.finditer(r"<img\b[^>]*>", div_block(s, 'class="view-content"')):
            u = re.search(r'data-src="([^"]+)"', tag.group(0)) or re.search(r'\ssrc="([^"]+)"', tag.group(0))
            if not u:
                continue
            u = re.sub(r"^https://btcdn\.etoland\.co\.kr/optimize/[^/]+/", "", html.unescape(u.group(1)))
            u = "https:" + u if u.startswith("//") else u
            if "/static/media/" in u and "/media/rank/" not in u and "/media/etc/" not in u and re.search(r"\.(jpe?g|png|webp|gif)$", u.split("?")[0], re.I):
                if ("img", u) not in imgs:
                    imgs.append(("img", u))
        return t, imgs
    if board == "ygosu":
        s = get(f"{YGOSU}/board/stars/{no}")
        m = re.search(r"<h3>(.*?)</h3>", s[max(0, s.find("yg-board-article-heading")):], re.S)
        t = re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", "", re.sub(r"<em>.*?</em>", "", m.group(1), flags=re.S)))).strip() if m else (title or "")
        t = re.sub(r"\.mp4$", "", t, flags=re.I).strip()
        body = div_block(s, 'id="body_contain"')
        body = re.sub(r'<div class="ygosu_banner".*?</div>', "", body, flags=re.S)
        vids = []
        for tag in re.finditer(r"<(source|video)\b[^>]*>", body):
            u = re.search(r'\ssrc=["\']([^"\']+)', tag.group(0))
            if u:
                u = html.unescape(u.group(1)).split("#")[0]
                u = "https:" + u if u.startswith("//") else u
                if "variant=poster" not in u and ("video", u) not in vids:
                    vids.append(("video", u))
        return t, vids
    if board == "mkrev":
        r = requests.get(f"{MKREV}/wp-json/wp/v2/posts/{int(no)}", params={"_fields": "id,title,content"},
                         headers={"User-Agent": UA}, timeout=60)
        r.raise_for_status()
        j = r.json()
        return html.unescape(j["title"]["rendered"]).strip(), _media_from(j["content"]["rendered"], MKREV)
    if board == "ggarzzak":
        s = get(f"{GGARZZAK}/bbs/board.php?bo_table=gif&wr_id={no}")
        m = re.search(r'<div class="view-wrap">\s*<h2[^>]*>(.*?)</h2>', s, re.S)
        t = html.unescape(re.sub(r"<[^>]+>", "", m.group(1))).strip() if m else (title or "")
        a = s.find('<div class="view-content">')
        if a < 0:
            return t, []
        ends = [k for k in (s.find(x, a) for x in ('class="view-tag', 'class="print-hide view-icon', 'id="viewcomment"',
                                                     'class="view-good-box', 'class="view-sns', 'class="view-btn')) if k > 0]
        media = _media_from(s[a:min(ends)] if ends else s[a:a + 200000], GGARZZAK, skip=("googlesyndication",))
        out = []
        for kind, u in media:
            if kind == "img" and "ggarzzak.com" in u:   # 이 사이트 자체 사진은 외부 링크 막힘
                continue
            u = re.sub(r"^https://imgur\.com/", "https://i.imgur.com/", u)   # imgur.com/X.mp4 는 i.imgur.com 으로 넘어감
            out.append((kind, u))
        return t, out
    return title or "", []


def read_post(board, no, title=None):
    HEYE_ONLY[0] = False
    if board in ("zzalbox", "jjalarc", "ygosu", "popi-idol", "mkrev", "ggarzzak", "inven", "etoland"):
        return read_post_new(board, no, title)
    if board.startswith("heye-"):
        s = get(f"{HEYE}/board/index.html?id={board[5:]}&no={no}")
        m = re.search(r"<title>([^<]*)</title>", s)
        raw = re.sub(r"^\s*\[[^\]]*\]\s*", "", html.unescape(m.group(1)).split(" :: ")[0]).strip() if m else ""
        # 설명 속 신체 부위 말은 무시하고(제목을 새로 지으므로) 이름으로 성인 확인 → 이름만 살려 순한 제목으로
        why = judge(re.sub("|".join(BAD_WORDS), " ", raw)) or None
        new = None if why else soften_title(raw)[0]
        media = [("img", u) for u in dict.fromkeys(re.findall(r'<img class="media_\d+" src="([^"]+)"', s))]
        # 영상은 imgur 같은 바깥 서버 mp4만 (heye 서버 영상은 외부 링크 차단이라 못 씀)
        vids = list(dict.fromkeys(re.findall(r'<source src="(https://[^"]+\.mp4)"', s)))
        HEYE_ONLY[0] = any("heye.kr" in u for u in vids)
        media += [("video", u) for u in vids if "heye.kr" not in u]
        return (new if new else f"{raw} [{why or '이름 못 찾음'}]"), media
    if board.startswith("pillsu-"):
        s = get(f"{PILLSU}/{board[7:]}/?idx={no}&bmode=view")
        m = re.search(r'"headline":\s*"([^"]+)"', s)
        raw = html.unescape(json.loads('"' + m.group(1) + '"')) if m else (title or "")
        # 제목은 [그룹 멤버] 이름만 쓰고 나머지 설명은 버림 → 이름으로 성인 확인 후 순한 제목을 새로 지음
        nm = re.match(r"\s*\[([^\]]+)\]", raw)
        why = judge(nm.group(1)) if nm else "이름 없음"
        new = _NEUTRAL_TPL[random.randrange(len(_NEUTRAL_TPL))].format(n=nm.group(1).strip()) if nm else raw
        im = re.search(r'"image":\s*\[(.*?)\]', s, re.S)
        urls = re.findall(r'"(https://cdn\.imweb\.me/upload/[^"]+)"', im.group(1)) if im else []
        return (new if not why else f"{raw} [{why}]"), [("img", u) for u in dict.fromkeys(urls)]
    if board == "kkzz":
        s = get(f"{KKZZ}/?vid={no}")
        base = KKZZ
        img_pat = r'[^"]*wp-content/uploads/[^"]+'
    elif board == "issuya":
        page = get(f"{ISSUYA}/bbs/board.php?bo_table=gallery&wr_id={no}")
        # 본문 칸(view-content)만 봄 — 페이지 아래 '최근 갤러리' 칸의 다른 글 사진이 섞이지 않게 (2026-10-22 제프: 1443·1445번 중복 사진)
        s = div_block(page, 'class="view-content')
        # 본문 사진은 줄인 파일(thumb-…_1000x…)로 보이고 원본 주소는 content 속성에 있음 → 원본으로 바꿔 읽음
        s = re.sub(r'<img([^>]*?)\scontent="([^"]+)"([^>]*?)\ssrc="[^"]+"', r'<img\1\3 src="\2"', s)
        base = ISSUYA
        img_pat = r'[^"]*/data/(?:file/gallery|editor)/[^"]+'
    else:
        s = get(f"{SITE}/{board}/{no}")
        m = re.search(r"<title>([^<]*)</title>", s)
        title = html.unescape(m.group(1)).split(" - ")[0].strip() if m else ""
        base = SITE
        img_pat = r'[^"]*/files/attach/images/\d+/\d+/\d+/[^"]+\.(?:gif|jpe?g|png|webp)'
    media = []
    # 이슈야 영상은 .webm이 많음 (2026-10-31: mp4만 찾아서 '움짤·사진 없음'으로 26건 건너뜀)
    for m in re.finditer(rf'<(?:video|source)[^>]*?\ssrc=["\']([^"\']+\.(?:mp4|webm)[^"\']*)["\']|<img[^>]*?\ssrc="({img_pat})"', s):
        u = html.unescape(m.group(1) or m.group(2))
        if u.startswith("//"):          # https: 가 빠진 주소 (2026-10-23, 1533·1534번 재생 안 됨)
            u = "https:" + u
        elif u.startswith("/"):
            u = base + re.sub(r"^/\./", "/", u)
        if "heye.kr/" in u:             # heye 서버 파일은 외부 링크 차단 → 안 씀
            HEYE_ONLY[0] = True
            continue
        kind = "video" if m.group(1) else "img"
        if (kind, u) not in media:
            media.append((kind, u))
    return title, media


def to_html(media):
    out = []
    for kind, u in media:
        u = html.escape(u, quote=True)
        if kind == "video":
            out.append(f'<p><video src="{u}" autoplay muted loop playsinline controls style="max-width:100%"></video></p>')
        else:
            out.append(f'<p><img src="{u}" style="max-width:100%"></p>')
    return "\n".join(out)


FRESH_ORDER = ["kkzz", "zzalbox", "jjalarc", "ygosu", "popi-idol", "etoland", "inven", "issuya", "mgall", "issue", "heye-uesrup", "heye-idol",
               "pillsu-hip", "pillsu-thigh", "pillsu-underhip", "pillsu-armpit", "pillsu-chest"]   # 최신 쪽을 볼 때의 순서. kgif·stars·ggor는 지난 글 재고(날짜 2025년)라 뺌 — 깊은 쪽 단계에서만
FRESH_PAGES = 2   # 2026-11-22 제프: 최신 글 위주 → 모든 원본의 앞 2쪽(최신)을 먼저 보고, 모자라면 깊은 쪽(옛 글)으로 채움


def candidates(need):
    """아직 안 올린 글을 찾음 — ① 모든 원본의 최신 쪽(1~FRESH_PAGES쪽)을 쪽 번호 순으로 돌아가며 먼저, ② 그래도 모자라면 원본별 깊은 쪽(옛 글). need개까지"""
    rec = load(POSTED, {"posted": {}, "skipped": {}})
    done_titles = {v["title"] for v in rec["posted"].values()} | {v["orig"] for v in rec["posted"].values() if v.get("orig")}
    done_norm = {_norm(x) for x in done_titles}
    found = []

    def scan(board, page, cap=None):
        """한 원본의 한 쪽을 훑어 found에 더함. 목록이 끝났으면 'end', need를 채웠으면 'full', 아니면 'ok'.
        cap: 이 원본에서 이번에 가져올 최대 개수(한 원본이 다 차지하지 않게)"""
        try:
            rows = list_page(board, page)
        except Exception as e:
            print(f"  [목록 실패] {board} {page}쪽: {e}")
            return "end"
        if not rows:
            return "end"
        for no, list_title in rows:
            key = f"{board}/{no}"
            if key in rec["posted"]:
                continue
            if key in rec["skipped"]:
                sk = rec["skipped"][key]
                # 기준이 풀린 단어(엉밑·가슴골 등)로 건너뛰었던 글은 다시 후보로 (2026-10-28)
                if sk.get("why", "").startswith(("신체 부위 단어", "누군지", "미성년", "그룹만")) and sk.get("title") and judge(sk["title"]) is None:
                    del rec["skipped"][key]
                # webm 못 읽어서 건너뛴 이슈야 글도 다시 후보로 (2026-10-31)
                elif board == "issuya" and sk.get("why") == "움짤·사진 없음" and not sk.get("webm"):
                    del rec["skipped"][key]
                else:
                    continue
            if list_title and judge(list_title):   # 목록 제목으로 먼저 거르면 글을 안 열어도 됨
                rec["skipped"][key] = {"title": list_title, "why": judge(list_title)}
                save(POSTED, rec)
                continue
            if any(f[0] == key for f in found):
                continue
            if cap is not None and sum(1 for f in found if f[0].startswith(board + "/")) >= cap:
                return "ok"
            try:
                title, media = read_post(board, no, list_title)
            except Exception as e:
                print(f"  [글 읽기 실패] {key}: {e}")
                continue
            # www.kgirls.net 영상은 게시 때 어차피 빠짐(localize) → 후보 단계에서 미리 빼서 '영상만 있는 kgirls 글'이 후보 자리를 차지하지 않게 (2026-11-22)
            media = [m for m in media if not (m[0] == "video" and "://www.kgirls.net/" in m[1])]
            why = judge(title) or (None if media else "heye 영상만(못 씀)" if HEYE_ONLY[0] else "움짤·사진 없음") or ("이미 올린 제목" if (title in done_titles or _norm(title) in done_norm) else None)
            if why:
                rec["skipped"][key] = {"title": title, "why": why, "webm": True}
                save(POSTED, rec)
                continue
            found.append((key, title, media))
            done_titles.add(title)
            done_norm.add(_norm(title))
            if len(found) >= need:
                return "full"
            time.sleep(1)
        return "ok"

    # ① 최신 글 먼저: 1쪽(모든 원본) → 2쪽(모든 원본). 움짤(영상)이 많은 원본을 먼저, 사진뿐인 pillsu는 뒤로
    #    한 원본이 다 차지하지 않게 원본마다 절반까지만 먼저 가져오고(2026-11-22), 그래도 모자라면 제한 없이 한 번 더
    for cap in (max(1, (need + 1) // 2), None):
        for page in range(1, FRESH_PAGES + 1):
            for board in FRESH_ORDER:
                if scan(board, page, cap) == "full":
                    return found
    # ② 모자라면 옛 글: 원본 순서대로 깊은 쪽
    for board in SOURCES:
        for page in range(FRESH_PAGES + 1, MAX_PAGE + 1):
            r = scan(board, page)
            if r == "full":
                return found
            if r == "end":
                break
    return found


def login():
    if os.environ.get("NUDETV_ADMIN_ID") and os.environ.get("NUDETV_ADMIN_PW"):
        uid, pw = os.environ["NUDETV_ADMIN_ID"], os.environ["NUDETV_ADMIN_PW"]
    else:
        uid, pw = [l.strip() for l in open(CRED, encoding="utf-8").read().splitlines()[:2]]
    r = requests.post(f"{API}/auth/login", json={"login_id": uid, "password": pw}, timeout=90)
    if r.status_code != 200:
        raise RuntimeError(f"로그인 실패 {r.status_code}")
    d = r.json()
    token = d.get("token") or d.get("accessToken") or (d.get("data") or {}).get("token")
    h = {"Authorization": f"Bearer {token}"}
    me = requests.get(f"{API}/auth/me", headers=h, timeout=30).json()
    nick = (me.get("user") or me.get("admin") or me or {}).get("nickname")
    if nick != ADMIN_NICK:
        raise RuntimeError(f"[계정 불일치] 기대 '{ADMIN_NICK}' / 로그인 '{nick}' → 등록 안 함")
    return h


def public_titles():
    try:
        r = requests.get(PUBLIC, params={"board": BOARD, "page": 1, "limit": 50}, timeout=60)
        return {p.get("title", "").strip() for p in (r.json().get("posts") or [])}
    except Exception:
        return set()


def new_site_titles():
    """황소티비 후방주의 최근 글 제목 (같은 제목 확인용). 2026-12-20: 공개 목록이 로그인 필요(401)로 바뀌어 어드민 목록(열쇠)으로 읽음"""
    for path, hdr in (("/api/admin/posts", {"Authorization": "Bearer " + (_new_key() or "")}), ("/api/posts", {})):
        try:
            r = requests.get(NEW_SITE + path, params={"board": NEW_BOARD, "limit": 200}, headers=dict({"User-Agent": UA}, **hdr), timeout=60)
            if r.status_code == 200:
                t = {p.get("title", "").strip() for p in (r.json().get("글") or [])}
                if t:
                    return t
        except Exception:
            pass
    return set()


def pick_nick(rec):
    nicks = load(NICKS, [])
    recent = [v.get("nick") for v in sorted(rec["posted"].values(), key=lambda v: v.get("at", ""))[-15:]]
    pool = [n for n in nicks if n not in recent] or nicks
    return random.choice(pool)


UPLOAD_BASE = "https://nudetv-v2-admin-backend.onrender.com"


def localize(media, h):
    """사진(jpg·png·webp)은 받아서 누드티비에 업로드한 주소로 바꿈 — 원본 사이트가 외부 사진 표시를 막아 엑박이 나서
    (2026-10-22 제프: 츠키-나띠 1433번 엑박). 움짤 mp4·GIF는 업로드하면 멈추므로 원본 주소 그대로. 업로드 실패한 사진은 뺌"""
    out = []
    for kind, u in media:
        path = u.split("?")[0].lower()
        if kind == "video" and "://www.kgirls.net/" in u:
            # www.kgirls.net 영상은 다른 사이트에서 링크하면 막힘(캐시돼 있을 때만 보임) → 넣지 않음 (2026-10-22, 1439번)
            print(f"    [영상 뺌] kgirls 링크 차단: {u[-40:]}")
            continue
        if kind == "video":
            # 올리기 전에 영상 파일이 실제로 열리는지 확인 (2026-10-24 제프: 1607번 — 원본에서 지워진 파일이 그대로 올라감)
            try:
                r = requests.get(u, headers={"User-Agent": UA, "Range": "bytes=0-1023"}, timeout=30, stream=True)
                alive = r.status_code in (200, 206) and r.headers.get("Content-Type", "").startswith("video/")
                r.close()
            except Exception:
                alive = False
            if not alive:
                print(f"    [영상 뺌] 열리지 않음: {u[-50:]}")
                continue
            out.append((kind, u))
            continue
        if path.endswith(".gif"):
            out.append((kind, u))
            continue
        try:
            img = requests.get(u, headers={"User-Agent": UA}, timeout=60)
            ctype = img.headers.get("Content-Type", "")
            if img.status_code != 200 or not ctype.startswith("image/"):
                raise RuntimeError(f"받기 실패 {img.status_code} {ctype}")
            name = os.path.basename(path) or "image.jpg"
            url, code = None, None
            for wait in (0, 10, 30):   # 누드티비 서버가 잠깐 502를 낼 때가 있어 3번까지 다시 시도
                time.sleep(wait)
                r = requests.post(f"{API}/upload", files={"image": (name, img.content, ctype)}, headers=h, timeout=120)
                code = r.status_code
                if code == 200:
                    url = (r.json() or {}).get("imageUrl")
                    break
            if not url:
                raise RuntimeError(f"업로드 실패 {code}")
            out.append(("img", url if url.startswith("http") else UPLOAD_BASE + url))
        except Exception as e:
            print(f"    [사진 뺌] {u[-50:]}: {e}")
    return out


def _new_key():
    k = os.environ.get("NUDE_NEW_KEY", "").strip()
    if not k:
        p = os.path.expanduser("~/.config/jeff/nude_new_key_umzzal.txt")
        if os.path.exists(p):
            k = open(p, encoding="utf-8").read().strip()
    return k


def badge_for(nick):
    """닉네임마다 배지를 하나로 고정 (athlete-01~99, 2026-11-17 새 사이트가 authorBadgeId 지원)"""
    import zlib
    return "athlete-%02d" % (zlib.crc32(nick.encode("utf-8")) % 99 + 1)


def new_site_post(key, title, nick, media):
    """같은 글을 새 사이트 후방주의 +19에도 올림. 어떤 오류도 밖으로 던지지 않음. 성공하면 새 글 id, 아니면 None"""
    nk = ""
    try:
        nk = _new_key()
        if not nk:
            print("  [새 사이트] 열쇠 없음 → 건너뜀")
            return None
        h = {"Authorization": "Bearer " + nk, "User-Agent": "Mozilla/5.0"}
        out = []
        for kind, u in media:
            if kind == "img":   # 사진은 받아서 새 사이트 /api/admin/media 에 올린 주소로 (실패하면 원래 주소)
                try:
                    img = requests.get(u, headers={"User-Agent": UA}, timeout=60)
                    ctype = img.headers.get("Content-Type", "image/jpeg").split(";")[0]
                    if img.status_code == 200 and ctype.startswith("image/"):
                        r = requests.post(NEW_SITE + "/api/admin/media", data=img.content,
                                          headers=dict(h, **{"content-type": ctype}), timeout=90)
                        src = (r.json() or {}).get("주소") if r.status_code in (200, 201) else ""
                        if src:
                            u = src
                except Exception:
                    pass
                if any(hh in u for hh in NOREF_HOSTS):   # 다시 올리기 실패 → 원래 주소는 외부에서 안 보이므로 뺌
                    continue
            elif kind == "video":   # 2026-12-29: 황소티비가 외부 영상 링크를 거절(422 미러링되지 않은 외부 핫링크)·kkzz/zzalbox 차단 → 영상도 받아서 /api/admin/media 에 올린 주소로
                try:
                    vr = requests.get(u, headers={"User-Agent": UA}, timeout=90)
                    vt = vr.headers.get("Content-Type", "video/mp4").split(";")[0]
                    if vr.status_code != 200 or not vt.startswith("video/"):
                        raise RuntimeError(f"받기 {vr.status_code}")
                    r = requests.post(NEW_SITE + "/api/admin/media", data=vr.content,
                                      headers=dict(h, **{"content-type": vt}), timeout=180)
                    src = (r.json() or {}).get("주소") if r.status_code in (200, 201) else ""
                    if not src:
                        raise RuntimeError(f"올리기 {r.status_code}")
                    u = src
                except Exception as e:
                    print(f"    [영상 뺌] 사이트에 올리지 못함: {u[-40:]} ({str(e)[:60]})")
                    continue
            out.append((kind, u))
        if not out:
            print(f"  [새 사이트 실패] {title} · 올릴 사진·영상이 없음")
            return "NOMEDIA"   # 사이트가 아닌 글 자체 문제(영상이 너무 커서 413 등) → 호출한 쪽이 건너뛰고 다음 글로 (2026-12-30)
        payload = {"board": NEW_BOARD, "title": title, "author": nick, "authorBadgeId": badge_for(nick), "body": to_html(out),
                   "visible": NEW_VISIBLE, "sourceKey": (NEW_PREFIX + key)[:100]}
        r = requests.post(NEW_SITE + "/api/admin/posts", json=payload, headers=h, timeout=90)
        t = r.json() if r.headers.get("content-type", "").startswith("application/json") else {}
        if r.status_code not in (200, 201) or not t.get("됨"):
            print(f"  [새 사이트 실패] {title} · {r.status_code} {str(t.get('까닭', ''))[:120]}")
            return None
        p = t.get("글") if isinstance(t.get("글"), dict) else {}
        pid = p.get("id") or str(t.get("주소", "")).strip("/").split("/")[-1]
        # 2026-12-29: 사이트가 걸러낸 글의 원본 번호가 남아 '이미 있음'(200)으로만 답함 → 실제로 있는지 확인, 없으면 원본 번호를 바꿔 다시 올림
        if r.status_code == 200:
            chk = requests.get(NEW_SITE + "/api/admin/posts/" + str(pid), headers=h, timeout=30)
            if not (chk.headers.get("content-type", "").startswith("application/json") and chk.json().get("됨")):
                payload["sourceKey"] = (NEW_PREFIX + key + "~2")[:100]
                r = requests.post(NEW_SITE + "/api/admin/posts", json=payload, headers=h, timeout=90)
                t = r.json() if r.headers.get("content-type", "").startswith("application/json") else {}
                if r.status_code not in (200, 201) or not t.get("됨"):
                    print(f"  [새 사이트 실패] {title} · 다시 올리기 {r.status_code} {str(t.get('까닭', ''))[:120]}")
                    return None
                p = t.get("글") if isinstance(t.get("글"), dict) else {}
                pid = p.get("id") or str(t.get("주소", "")).strip("/").split("/")[-1]
                print(f"  [새 사이트] 걸러진 글 흔적 때문에 원본 번호를 바꿔 다시 올림")
        print(f"  [새 사이트 {'이미 있음' if r.status_code == 200 else '게시 완료'}] {title} → {pid}")
        return pid
    except Exception as e:
        print("  [새 사이트 오류]", str(e).replace(nk, "***")[:200] if nk else str(e)[:200])
        return None


def prepare_new_only(media):
    """옛 사이트 없이 황소티비에만 올릴 때: localize()의 '쓸 수 있는지 확인'만 하고(업로드는 new_site_post가 함)
    kgirls 영상·열리지 않는 영상·받을 수 없는 사진은 뺌"""
    out = []
    for kind, u in media:
        path = u.split("?")[0].lower()
        if kind == "video":
            if "://www.kgirls.net/" in u:
                print(f"    [영상 뺌] kgirls 링크 차단: {u[-40:]}")
                continue
            try:
                r = requests.get(u, headers={"User-Agent": UA, "Range": "bytes=0-1023"}, timeout=30, stream=True)
                alive = r.status_code in (200, 206) and r.headers.get("Content-Type", "").startswith("video/")
                r.close()
            except Exception:
                alive = False
            if not alive:
                print(f"    [영상 뺌] 열리지 않음: {u[-50:]}")
                continue
        elif not path.endswith(".gif"):
            try:
                img = requests.get(u, headers={"User-Agent": UA}, timeout=60)
                if img.status_code != 200 or not img.headers.get("Content-Type", "").startswith("image/"):
                    raise RuntimeError(img.status_code)
            except Exception as e:
                print(f"    [사진 뺌] 받기 실패: {u[-50:]} ({e})")
                continue
        out.append((kind, u))
    return out


def post_items(items, h, existing):
    """후보 목록을 올림. (올린 개수, 등록 실패가 있었는지)를 돌려줌"""
    rec = load(POSTED, {"posted": {}, "skipped": {}})   # candidates()가 기록한 건너뜀을 포함해 다시 읽음
    count, failed = 0, False
    for key, title, media in items:
        orig = title
        recent = [p["tpl"] for p in sorted(rec["posted"].values(), key=lambda p: p.get("at", ""))[-8:] if p.get("tpl") is not None]
        if is_risky(orig):   # 2026-12-16: 몸매·노출 표현이 있으면 '이름 + 상황' 제목으로 새로 지음
            used_norm = {_norm(x) for x in existing} | {_norm(v.get("title")) for v in rec["posted"].values()}
            cleaned = clean_title(orig)   # 걸리는 단어만 빼 보고, 안 되면 '이름 + 상황'으로
            if cleaned and _norm(cleaned) not in used_norm and not is_risky(cleaned):
                title, tpl = varied_title(cleaned, tuple(recent))
            else:
                title, tpl = safe_title(orig, used_norm, tuple(recent))
            if title is None:
                rec["skipped"][key] = {"title": orig, "why": "제목 순화 불가(이름을 못 찾음)"}
                save(POSTED, rec)
                print(f"  [건너뜀] {orig}: 제목을 순하게 바꿀 이름을 못 찾음")
                continue
        else:
            title, tpl = varied_title(orig, tuple(recent))
        seen_norm = {_norm(x) for x in existing} | {_norm(v.get("title")) for v in rec["posted"].values()} | {_norm(v.get("orig")) for v in rec["posted"].values() if v.get("orig")}
        if title in existing or orig in existing or _norm(title) in seen_norm or _norm(orig) in seen_norm:
            rec["skipped"][key] = {"title": title, "why": "게시판에 같은 제목 있음"}
            save(POSTED, rec)
            continue
        # 다른 글에 이미 쓴 원본 사진·영상은 뺌 (사이트 구조를 잘못 읽어 같은 사진이 여러 글에 붙는 것 방지, 2026-10-22)
        used = {x for p in rec["posted"].values() for x in p.get("urls", [])}
        media = [(k, x) for k, x in media if x not in used]
        src_urls = [x for _, x in media]
        media = localize(media, h) if OLD_SITE else prepare_new_only(media)
        if not media:
            rec["skipped"][key] = {"title": title, "why": "움짤·사진 없음"}
            save(POSTED, rec)
            print(f"  [건너뜀] {title}: 쓸 수 있는 움짤·사진 없음")
            continue
        nick = pick_nick(rec)
        if OLD_SITE:
            body = {"board_type": BOARD, "title": title, "content": to_html(media), "author_nickname": nick,
                    "author_level": 99, "is_notice": False, "is_pinned": False, "is_published": True}
            r = requests.post(f"{API}/posts", json=body, headers=h, timeout=90)
            if r.status_code not in (200, 201):
                print(f"  [등록 실패] {title}: {r.status_code} {r.text[:200]}")
                failed = True
                continue
            d = r.json()
            pid = (d.get("post") or d.get("data") or d).get("id")
            rec["posted"][key] = {"id": pid, "title": title, "nick": nick, "media": len(media),
                                  "at": now().strftime("%Y-%m-%d %H:%M"), "urls": src_urls, "orig": orig, "tpl": tpl}
            save(POSTED, rec)
            new_id = new_site_post(key.replace(" ", ""), title, nick, media)   # 새 사이트에도(실패해도 옛 사이트 게시는 그대로)
            if new_id:
                rec["posted"][key]["new"] = new_id
                save(POSTED, rec)
        else:   # 황소티비에만 (옛 사이트 글 번호 id는 None)
            new_id = new_site_post(key.replace(" ", ""), title, nick, media)
            if new_id == "NOMEDIA":   # 올릴 수 있는 사진·영상이 하나도 없음 → 같은 글이 계속 막지 않게 건너뜀
                rec["skipped"][key] = {"title": title, "why": "사이트에 올릴 사진·영상 없음(영상 용량 초과 등)"}
                save(POSTED, rec)
                print(f"  [건너뜀] {title}: 사이트에 올릴 사진·영상 없음")
                continue
            if not new_id:
                print(f"  [등록 실패] {title}: 황소티비 등록 안 됨")
                failed = True
                continue
            pid = None
            rec["posted"][key] = {"id": None, "title": title, "nick": nick, "media": len(media),
                                  "at": now().strftime("%Y-%m-%d %H:%M"), "urls": src_urls, "orig": orig, "tpl": tpl, "new": new_id}
            save(POSTED, rec)
        count += 1
        print(f"  [게시 완료] {pid or '황소티비'} · {nick} · {title} (움짤·사진 {len(media)}개)")
        time.sleep(random.randint(20, 90))
    return count, failed


def submit(n):
    """n개를 올림. 후보가 건너뛰어지면(사진·영상 없음, 같은 제목 등) 다음 후보로 채움 (최대 6번, 2026-10-28 누락 방지)"""
    h = existing = None
    count = 0
    for _ in range(6):
        items = candidates(n - count)
        if not items:
            break
        if h is None:
            h = login() if OLD_SITE else {}
            existing = public_titles() if OLD_SITE else new_site_titles()
        got, failed = post_items(items, h, existing)
        count += got
        if count >= n or failed:   # 등록이 실패한 실행은 같은 일을 반복하지 않고 다음 실행에 맡김
            break
    if h is None:
        print("[올릴 글 없음]")
    return count


def today_plan():
    """날마다 랜덤 개수(20~30)·24시간 랜덤 시각을 정해 schedule.json에 기록"""
    today = now().strftime("%Y-%m-%d")
    sch = load(SCHEDULE, {})
    if sch.get("date") != today:
        # 지난 날짜의 예정·올린 개수는 history에 남김 (매일 아침 점검 작업이 달력에 씀)
        hist = sch.get("history", {})
        if sch.get("date"):
            hist[sch["date"]] = {"target": len(sch.get("slots", [])), "carry": sch.get("carry", 0),
                                 "done": sch.get("done", 0)}
        hist = dict(sorted(hist.items())[-60:])
        # 어제 못 올린 개수는 오늘로 넘겨서 먼저 올림 (자정 넘어 서버가 늦게 깨어나도 누락 없게, 2026-10-20 제프)
        # 전날 넘어온 개수도 더해서 계산 (11-13 넘어온 1개를 또 못 올렸는데 0으로 계산돼 사라졌던 버그, 2026-11-14)
        carry = max(0, len(sch.get("slots", [])) + sch.get("carry", 0) - sch.get("done", 0)) if sch.get("date") else 0
        n = random.randint(*PER_DAY)
        mins = sorted(random.sample(range(24 * 60), n))
        slots = [f"{m // 60:02d}:{m % 60:02d}" for m in mins]
        # 맨 처음 시작한 날만 이미 지난 시각을 건너뜀 (날짜가 바뀔 때는 건너뛰지 않음)
        first = not sch.get("date")
        done = sum(1 for t in slots if t < now().strftime("%H:%M")) if first else 0
        sch = {"date": today, "slots": slots, "done": done, "carry": carry, "history": hist}
        save(SCHEDULE, sch)
    return sch


def auto():
    sch = today_plan()
    due = sch.get("carry", 0) + sum(1 for t in sch["slots"] if t <= now().strftime("%H:%M"))
    need = min(due - sch["done"], MAX_PER_RUN)
    print(f"[{now():%Y-%m-%d %H:%M}] 오늘 {len(sch['slots'])}개 예정(+어제 넘어온 {sch.get('carry', 0)}) · 지금까지 예정 {due} · 올림 {sch['done']}")
    if need <= 0:
        return
    got = submit(need)
    sch["done"] += got
    save(SCHEDULE, sch)


def preview():
    sch = today_plan()
    print(f"오늘 {len(sch['slots'])}개 예정: {' '.join(sch['slots'])} (올림 {sch['done']})")
    for key, title, media in candidates(5):
        print(f"  {key}  {title}  (움짤·사진 {len(media)}개)")
    rec = load(POSTED, {"posted": {}, "skipped": {}})
    print(f"건너뛴 글 {len(rec['skipped'])}개 (이유는 posted.json)")


if __name__ == "__main__":
    try:
        if "--auto" in sys.argv:
            auto()
        elif "--submit" in sys.argv:
            submit(1)
        else:
            preview()
    except Exception as e:
        print(f"[오류] {e}")
        sys.exit(1)
