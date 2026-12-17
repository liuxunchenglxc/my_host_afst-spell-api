from fastapi import FastAPI, Body, Path, Query, HTTPException, Header
from pydantic import BaseModel
import hmac
import os
from personal_store import PersonalStore
import hashlib
from random import choices, choice, seed
from typing import Dict, List
from pypinyin import lazy_pinyin
import re
import time
from dotenv import load_dotenv
from collections_store import public_collections, CollectionStoreError

load_dotenv()

def sha256(data: str | bytes) -> str:
    if isinstance(data, str):
        data = data.encode("utf-8")
    return hashlib.sha256(data).hexdigest()

# fastapi dev main.py --port 8600
# fastapi run main.py --port 8600
# uvicorn main:app --host 0.0.0.0 --port 8600
app = FastAPI(
    title="肯定句混沌咒语API",
    description="肯定句集合查询与混沌咒语生成",
    version="1.0.0",
    docs_url="/docs",
    redoc_url="/redoc",
    openapi_url="/openapi.json",
    root_path="/afsp-api"
)

STORE_TOKEN = os.environ.get("STORE_TOKEN", "")

ps = PersonalStore(base_url="http://127.0.0.1:8400/", token=STORE_TOKEN)

innertune_list, innertune_list_analysis, innertune_list_neighbors, root_node_id, innertune_cls = {}, {}, {}, {}, {}

last_time_update = 0

def update_innertune():
    global last_time_update, innertune_list, innertune_list_analysis, innertune_list_neighbors, root_node_id, innertune_cls
    if time.time() - last_time_update < 24 * 3600:
        return
    
    innertune_list = ps.load_json("innertune_list.json")
    innertune_list_analysis = ps.load_json("innertune_list_analysis.json")
    innertune_list_neighbors = ps.load_json("innertune_list_neighbors.json")
    
    innertune_cls = ps.load_json("innertune_cls.json")
    for k, v in innertune_cls.items():
        for kk, vv in innertune_cls[k].items():
            vvs = []
            for vvv in vv:
                vvs.append(sha256(vvv))
            innertune_cls[k][kk] = vvs
            
    innertune_en_cn = ps.load_json("innertune_en_cn.json")
    for k, v in innertune_cls.items():
        for kk, vv in v.items():
            kk_cn = innertune_en_cn[kk]
            vvs = {
                "cn": kk_cn,
                "uids": vv,
            }
            innertune_cls[k][kk] = vvs
        k_cn = innertune_en_cn[k]
        innertune_cls[k]["cn"] = k_cn
    del innertune_en_cn
    
    last_time_update = time.time()

update_innertune()

uids: Dict[str, str] = {}
for k in innertune_list_analysis:
    uid = sha256(k)
    uids[uid] = k

def get_sentences_by_uid(uid: str):
    url = uids[uid]
    sentences = innertune_list["contents"][url]["sentences"]
    return sentences

def get_sentences_by_uid_list(uid_list: List[str]):
    sentences = []
    for uid in uid_list:
        sentences += get_sentences_by_uid(uid)
    return sentences

def text_to_spell_units(text: str):
    text = "".join(lazy_pinyin(text))
    A2Z = re.compile("[A-Za-z]")
    chars = [c for c in text if A2Z.fullmatch(c)]
    chars.reverse()
    text = "".join(chars).lower()
    YY = re.compile("[aeiou]")
    FY = re.compile("[bcdfghjklmnprstvwyz]")
    spell_units = []
    fy = None
    for c in text:
        if not fy:
            if FY.fullmatch(c):
                fy = c
        else:
            if YY.match(c):
                spell_units.append(fy + c)
                fy = None
    return spell_units

def random_spell(spell_units: List[str], aim_num: int = 12):
    n = len(spell_units)
    if n <= aim_num:
        return spell_units
    d = n / aim_num
    res = []
    for i in range(aim_num):
        start_i = int(i * d)
        end_i = int((i + 1) * d)
        if i == aim_num - 1:
            res.append(choice(spell_units[start_i:]))
        else:
            res.append(choice(spell_units[start_i:end_i]))
    return res

def form_spell_en(spell_units: List[str], word_len: int = 3, word_end: str = " ", line_len: int = 4, line_end: str = "\n\n"):
    res = [
            u + line_end if i % (word_len * line_len) == (word_len * line_len - 1) else 
            u + word_end if i % (word_len) == (word_len - 1) else 
            u 
            for i, u in enumerate(spell_units)
           ]
    return "".join(res).title().strip()

def form_spell_cn(spell_en: str, word_len: int = 3, word_end: str = " ", line_len: int = 4, line_end: str = "\n\n"):
    PHONETIC_MAP = {
        "ba": "吧", "be": "贝", "bi": "比", "bo": "波", "bu": "不", "by": "笔",
        "ca": "擦", "ce": "册", "ci": "次", "co": "错", "cu": "粗", "cy": "刺",
        "da": "大", "de": "得", "di": "低", "do": "多", "du": "度", "dy": "地",
        "fa": "发", "fe": "费", "fi": "菲", "fo": "佛", "fu": "夫", "fy": "非",
        "ga": "嘎", "ge": "各", "gi": "给", "go": "勾", "gu": "姑", "gy": "鸡",
        "ha": "哈", "he": "喝", "hi": "希", "ho": "获", "hu": "呼", "hy": "嘿",
        "ja": "家", "je": "接", "ji": "及", "jo": "焦", "ju": "居", "jy": "基",
        "ka": "卡", "ke": "科", "ki": "克", "ko": "扣", "ku": "哭", "ky": "开",
        "la": "啦", "le": "乐", "li": "里", "lo": "罗", "lu": "路", "ly": "立",
        "ma": "妈", "me": "么", "mi": "米", "mo": "莫", "mu": "木", "my": "密",
        "na": "那", "ne": "呢", "ni": "拟", "no": "诺", "nu": "努", "ny": "尼",
        "pa": "帕", "pe": "配", "pi": "皮", "po": "泼", "pu": "普", "py": "匹",
        "ra": "绕", "re": "热", "ri": "日", "ro": "若", "ru": "如", "ry": "日",
        "sa": "撒", "se": "色", "si": "丝", "so": "搜", "su": "苏", "sy": "西",
        "ta": "塔", "te": "特", "ti": "体", "to": "托", "tu": "图", "ty": "提",
        "va": "瓦", "ve": "微", "vi": "威", "vo": "沃", "vu": "乌", "vy": "威",
        "wa": "挖", "we": "喂", "wi": "威", "wo": "卧", "wu": "屋", "wy": "威",
        "za": "扎", "ze": "则", "zi": "字", "zo": "作", "zu": "足", "zy": "资",
        "ya": "亚", "ye": "叶", "yi": "以", "yo": "尤", "yu": "羽",
    }
    lines = spell_en.lower().split("\n")
    words = []
    for l in lines:
        words += l.split(" ")
    A2Z = re.compile("[a-z]")
    res = []
    for w in words:
        if w:
            w = A2Z.match(w).string
            for i in range(len(w) // 2):
                j = w[2*i:2*i+2]
                c = PHONETIC_MAP[j]
                res.append(c)
    res = [
            c + line_end if i % (word_len * line_len) == (word_len * line_len - 1) else 
            c + word_end if i % (word_len) == (word_len - 1) else 
            c 
            for i, c in enumerate(res)
            ]
    return "".join(res).strip()

@app.get(
        "/get_all_list",
        summary="获取全部肯定句列表",
        description="获取全部肯定句列表，返回uid, title, intro, core_sentence数组",
        responses={
            200: {
                "description": "成功返回数组",
                "content": {
                    "application/json": {
                        "example": [
                            {
                                "uid": "c61e0d38755378de9dd7e86924dfb98096aeecb74c5902f218858d9f10fbc1ce",
                                "title": "成为舞者",
                                "intro": "拥抱节奏、动作，以及通过舞蹈表达自我的激情。",
                                "core_sentence": "我知道我每一步的进展都在强化我的舞蹈之路"
                            },
                            {
                                "uid": "d5bd6c2951c4d5a47919a86f7c65371ef4b23709eccb4c1360a644f9c05c7041",
                                "title": "成为牙医",
                                "intro": "深入探索口腔健康、护理以及打造美丽笑容的艺术。",
                                "core_sentence": "我专注于成为一名可靠的牙医的之路"
                            },
                            {
                                "uid": "95ed1923dcc16bb53ed83c20f06d72f7601f21f365b893f58a18eec05e47149c",
                                "title": "成为医生",
                                "intro": "致力于治疗、护理以及庞大的医学和人类健康领域。",
                                "core_sentence": "我知道我所克服的每一个挑战都让我成为一名更优秀的未来医生"
                            },
                        ]
                    }
                }
            }
        }
    )
def get_all_list(lang: str = Query("cn", description="语言标志，cn 或 en。")):
    update_innertune()
    if lang in ["en", "cn"]:
        res = []
        for uid in uids:
            url = uids[uid]
            item = innertune_list_analysis[url]
            res.append({
                "uid": uid,
                "title": item[f"title_{lang}"],
                "intro": item[f"intro_{lang}"],
                "core_sentence": item[f"core_sentence_{lang}"],
            })
        return res
    else:
        return {"error": "Not support language"}

@app.get(
        "/get_random_list",
        summary="随机获取肯定句列表",
        description="随机获取肯定句列表，返回uid, title, intro, core_sentence数组",
        responses={
            200: {
                "description": "成功返回数组",
                "content": {
                    "application/json": {
                        "example": [
                            {
                                "uid": "40798ab0c3bec868057cfb5c3e6a2dc1529a090c5929c9b9cdc5ee2178267f0d",
                                "title": "克服甲基苯丙胺成瘾",
                                "intro": "重新掌控你的生活，摆脱甲基苯丙胺的束缚。",
                                "core_sentence": "我完全致力于我的康复过程"
                            },
                            {
                                "uid": "25e88b86af887ef97ff315753b6409841c4f615f0f6f1f44b409404b03f511ce",
                                "title": "关系不安全感",
                                "intro": "在爱情中寻求安全感，相信你们之间的纽带。",
                                "core_sentence": "我喜欢我们彼此激发信心的方式"
                            },
                            {
                                "uid": "1643ae0772725dd160a00540cac8ab8fda04518195c70f28280ffb4654d25290",
                                "title": "成功心态",
                                "intro": "培养胜者心态，为每一次成功做好准备。",
                                "core_sentence": "我知道我正在正确的道路上，成功是不可避免的"
                            }
                        ]
                    }
                }
            }
        }
    )
def get_random_list(count: int = Query("10", description="随机获取的数量"), lang: str = Query("cn", description="语言标志，cn 或 en。")):
    update_innertune()
    if lang in ["en", "cn"]:
        res = []
        for uid in choices(list(uids.keys()), k=count):
            url = uids[uid]
            item = innertune_list_analysis[url]
            res.append({
                "uid": uid,
                "title": item[f"title_{lang}"],
                "intro": item[f"intro_{lang}"],
                "core_sentence": item[f"core_sentence_{lang}"],
            })
        return res
    else:
        return {"error": "Not support language"}

@app.get(
        "/get_list_by_uid",
        summary="依据uid获取指定肯定句列表",
        description="依据uid获取指定肯定句列表，返回uid, title, intro, core_sentence",
        responses={
            200: {
                "description": "成功返回数组",
                "content": {
                    "application/json": {
                        "example": {
                            "uid": "1643ae0772725dd160a00540cac8ab8fda04518195c70f28280ffb4654d25290",
                            "title": "成功心态",
                            "intro": "培养胜者心态，为每一次成功做好准备。",
                            "core_sentence": "我知道我正在正确的道路上，成功是不可避免的"
                        }
                    }
                }
            }
        }
    )
def get_list_by_uid(uid: str = Query(..., description="uid"), lang: str = Query("cn", description="语言标志，cn 或 en。")):
    update_innertune()
    if lang in ["en", "cn"]:
        url = uids[uid]
        item = innertune_list_analysis[url]
        res = {
            "uid": uid,
            "title": item[f"title_{lang}"],
            "intro": item[f"intro_{lang}"],
            "core_sentence": item[f"core_sentence_{lang}"],
        }
        return res
    else:
        return {"error": "Not support language"}

@app.get(
        "/get_list_by_uid_list",
        summary="依据uid列表获取指定肯定句列表",
        description="依据uid列表获取指定肯定句列表，返回uid, title, intro, core_sentence数组",
        responses={
            200: {
                "description": "成功返回数组",
                "content": {
                    "application/json": {
                        "example": [
                            {
                                "uid": "1643ae0772725dd160a00540cac8ab8fda04518195c70f28280ffb4654d25290",
                                "title": "成功心态",
                                "intro": "培养胜者心态，为每一次成功做好准备。",
                                "core_sentence": "我知道我正在正确的道路上，成功是不可避免的"
                            },
                            {
                                "uid": "c61e0d38755378de9dd7e86924dfb98096aeecb74c5902f218858d9f10fbc1ce",
                                "title": "成为舞者",
                                "intro": "拥抱节奏、动作，以及通过舞蹈表达自我的激情。",
                                "core_sentence": "我知道我每一步的进展都在强化我的舞蹈之路"
                            }
                        ]
                    }
                }
            }
        }
    )
def get_list_by_uid_list(uid_list: List[str] = Query(description="uid的列表"), lang: str = Query("cn", description="语言标志，cn 或 en。")):
    update_innertune()
    if lang in ["en", "cn"]:
        res = []
        for uid in uid_list:
            url = uids[uid]
            item = innertune_list_analysis[url]
            res.append({
                "uid": uid,
                "title": item[f"title_{lang}"],
                "intro": item[f"intro_{lang}"],
                "core_sentence": item[f"core_sentence_{lang}"],
            })
        return res
    else:
        return {"error": "Not support language"}


class UIDListRequest(BaseModel):
    uid_list: List[str]
    lang: str = "cn"


class UIDSpellRequest(BaseModel):
    uid_list: List[str]
    lang: str = "cn"
    spell_len: int = 36
    word_len: int = 3
    word_end: str = " "
    line_len: int = 4
    line_end: str = "\\n\\n"


@app.post(
    "/get_list_by_uid_list",
    summary="通过 JSON 请求体批量获取肯定句",
    description="与旧 GET 接口返回相同数据；UID 列表放在 JSON 请求体中，不占用 URL 查询参数。",
)
def post_list_by_uid_list(payload: UIDListRequest):
    update_innertune()
    if payload.lang not in ["en", "cn"]:
        return {"error": "Not support language"}
    res = []
    for uid in payload.uid_list:
        url = uids[uid]
        item = innertune_list_analysis[url]
        res.append({
            "uid": uid,
            "title": item[f"title_{payload.lang}"],
            "intro": item[f"intro_{payload.lang}"],
            "core_sentence": item[f"core_sentence_{payload.lang}"],
        })
    return res

@app.get(
        "/get_spell_by_uid",
        summary="依据uid获取指定肯定句列表对应的咒语",
        description="依据uid获取指定肯定句列表对应的咒语，返回一个咒语文本",
        responses={
            200: {
                "description": "成功返回数组",
                "content": {
                    "application/json": {
                        "example": "Horefo Helity Fehote Hocumi\n\nTicute Boture Pohofy Haruve\n\nDilare Rarody Dacusa Dupalu\n\n汉音：\n\n获热佛 喝里提 费获特 获粗米\n\n体粗特 波图热 泼获非 哈如微\n\n低啦热 绕若地 大粗撒 度帕路"
                    }
                }
            }
        }
    )
def get_spell_by_uid(uid: str = Query(..., description="uid"), lang: str = Query("cn", description="语言标志，cn 或 en。"), 
                     spell_len: int = Query(36, description="咒语音节总数"), 
                     word_len: int = Query(3, description="咒语单词音节数"),
                     word_end: str = Query(" ", description="咒语单词结尾字符"),
                     line_len: int = Query(4, description="咒语一行单词数"),
                     line_end: str = Query("\n\n", description="咒语一行结尾字符")):
    sc = int(time.time() / 7200)
    seed(sc)
    update_innertune()
    sentences = get_sentences_by_uid(uid)
    spell_units = text_to_spell_units("".join(sentences))
    spell_units = random_spell(spell_units, spell_len)
    spell_en = form_spell_en(spell_units, word_len, word_end, line_len, line_end)
    if lang == "en":
        return spell_en
    elif lang == "cn":
        spell_cn = form_spell_cn(spell_en, word_len, word_end, line_len, line_end)
        return spell_en + "\n\n汉音：\n\n" + spell_cn
    else:
        return {"error": "Not support language"}

@app.get(
        "/get_spell_by_uid_list",
        summary="依据uid_list获取肯定句列表对应的咒语",
        description="依据uid_list获取肯定句列表对应的咒语，返回一个咒语文本",
        responses={
            200: {
                "description": "成功返回数组",
                "content": {
                    "application/json": {
                        "example": "Nuputo Holeha Tigire Nedesy\n\nSiseda Midice Rigici Dutute\n\nHeresa Tecuny Tirala Sefito\n\n汉音：\n\n努普托 获乐哈 体给热 呢得西\n\n丝色大 米低册 日给次 度图特\n\n喝热撒 特粗尼 体绕啦 色菲托"
                    }
                }
            }
        }
    )
def get_spell_by_uid_list(uid_list: list[str] = Query(description="uid的列表"), lang: str = Query("cn", description="语言标志，cn 或 en。"),
                     spell_len: int = Query(36, description="咒语音节总数"), 
                     word_len: int = Query(3, description="咒语单词音节数"),
                     word_end: str = Query(" ", description="咒语单词结尾字符"),
                     line_len: int = Query(4, description="咒语一行单词数"),
                     line_end: str = Query("\n\n", description="咒语一行结尾字符")):
    sc = int(time.time() / 7200)
    seed(sc)
    update_innertune()
    sentences = get_sentences_by_uid_list(uid_list)
    spell_units = text_to_spell_units("".join(sentences))
    spell_units = random_spell(spell_units, spell_len)
    spell_en = form_spell_en(spell_units, word_len, word_end, line_len, line_end)
    if lang == "en":
        return spell_en
    elif lang == "cn":
        spell_cn = form_spell_cn(spell_en, word_len, word_end, line_len, line_end)
        return spell_en + "\n\n汉音：\n\n" + spell_cn
    else:
        return {"error": "Not support language"}


@app.post(
    "/get_spell_by_uid_list",
    summary="通过 JSON 请求体生成肯定句集合对应的咒语",
    description="与旧 GET 接口使用相同的生成算法和两小时随机周期；UID 列表放在 JSON 请求体中。",
)
def post_spell_by_uid_list(payload: UIDSpellRequest):
    sc = int(time.time() / 7200)
    seed(sc)
    update_innertune()
    sentences = get_sentences_by_uid_list(payload.uid_list)
    spell_units = text_to_spell_units("".join(sentences))
    spell_units = random_spell(spell_units, payload.spell_len)
    spell_en = form_spell_en(
        spell_units,
        payload.word_len,
        payload.word_end,
        payload.line_len,
        payload.line_end,
    )
    if payload.lang == "en":
        return spell_en
    elif payload.lang == "cn":
        spell_cn = form_spell_cn(
            spell_en,
            payload.word_len,
            payload.word_end,
            payload.line_len,
            payload.line_end,
        )
        return spell_en + "\\n\\n汉音：\\n\\n" + spell_cn
    return {"error": "Not support language"}

@app.get(
        "/get_neighbors_by_uid",
        summary="依据uid获取指定肯定句列表的邻居列表",
        description="依据uid获取指定肯定句列表的邻居列表，返回uid, similarity列表",
        responses={
            200: {
                "description": "成功返回数组",
                "content": {
                    "application/json": {
                        "example": [
                            {
                                "uid": "2df464c841ad1fdc5814562a24988ec73859d9d17dac86a568384a6b515ac565",
                                "similarity": 0.9534239768981934
                            },
                            {
                                "uid": "e8d2a446decf17032cdf0a8b8d69ec47432c0e1b98952130dec15d89471165ad",
                                "similarity": 0.947090744972229
                            },
                            {
                                "uid": "39dcbeb3803d2e76a495d1a2f43480abed364d056832b3619319898bdc8312d0",
                                "similarity": 0.9371217489242554
                            },
                            {
                                "uid": "1e74b93d0d95fe069cbbc80e3f25cdf7082c9cc0424a4fad6c70ab19f38c6042",
                                "similarity": 0.928223729133606
                            },
                            {
                                "uid": "cbe4dc88730748213b33c8faba633dff169c090f902f1852b3d5d87a1c87ecc3",
                                "similarity": 0.9278191328048706
                            },
                            {
                                "uid": "915d97220c32e5d59421fb39d829a72cf603fab391e706e230c50e4218f77149",
                                "similarity": 0.9247965812683105
                            },
                            {
                                "uid": "7b89b0e571d49c74c578438e37f7f8eb566870ad675123fff935ccf8923ce475",
                                "similarity": 0.9181898236274719
                            },
                            {
                                "uid": "478b088074f065f4957f4776c474701e5ab2cfa2b756880c266ac4f10317d4fc",
                                "similarity": 0.9118777513504028
                            },
                            {
                                "uid": "f25ff944bc0f0ae355513df8d9a51b5ced23bbf7325505ef98d62af94924efd8",
                                "similarity": 0.902168333530426
                            },
                            {
                                "uid": "2b41346766c6e5be889ae25f123897e0b27eb6b197644182e8e8121e330fd826",
                                "similarity": 0.8936211466789246
                            }
                        ]
                    }
                }
            }
        }
    )
def get_neighbors_by_uid(uid: str = Query(..., description="uid")):
    update_innertune()
    url = uids[uid]
    items = innertune_list_neighbors[url]
    res = []
    for item in items:
        res.append({
            "uid": sha256(item["playlist_id"]),
            "similarity": item["similarity"],
        })
    return res

@app.get(
    "/get_cls",
    summary="获取指定肯定句列表的分类集合",
    description="获取指定肯定句列表的分类集合，返回分类双语列表或者uid列表（无下一级分类）",
    responses={
        200: {
            "description": "成功返回数组",
            "content": {
                "application/json": {
                    "examples": {
                        "bilingual_categories": {
                            "summary": "返回分类双语列表",
                            "value": {
                                "en": [
                                    "Aspire to Become",
                                    "Poker",
                                    "Professions",
                                    "School Success"
                                ],
                                "cn": [
                                    "立志成为",
                                    "扑克",
                                    "职业",
                                    "学校成功"
                                ]
                            }
                        },
                        "category_uids": {
                            "summary": "返回无下一级分类的分类UID列表",
                            "value": [
                                "c61e0d38755378de9dd7e86924dfb98096aeecb74c5902f218858d9f10fbc1ce",
                                "d5bd6c2951c4d5a47919a86f7c65371ef4b23709eccb4c1360a644f9c05c7041",
                                "95ed1923dcc16bb53ed83c20f06d72f7601f21f365b893f58a18eec05e47149c"
                            ]
                        }
                    }
                }
            }
        }
    }
)
def get_cls(cls_key_1: str = Query("root", description="一级分类key，默认获取根分类，统一英文"), cls_key_2: str = Query("root", description="🎧分类key，默认获取本级分类，统一英文")):
    update_innertune()
    if cls_key_1 == "root":
        res_en = [k for k in innertune_cls if k != "cn"]
        res_cn = [v["cn"] for v in innertune_cls.values() if type(v) == dict]
        res = {
            "en": res_en,
            "cn": res_cn,
        }
    elif cls_key_2 == "root":
        res_en = [k for k in innertune_cls[cls_key_1] if k != "cn"]
        # 如果只有一个，则提前返回
        if len(res_en) == 1:
            return innertune_cls[cls_key_1][res_en[0]]["uids"]
        res_cn = [v["cn"] for v in innertune_cls[cls_key_1].values() if type(v) == dict]
        res = {
            "en": res_en,
            "cn": res_cn,
        }
    else:
        res = innertune_cls[cls_key_1][cls_key_2]["uids"]
        
    return res

# Public collections ---------------------------------------------------------

class PublicCollectionRequest(BaseModel):
    name: str
    description: str = ""
    uid_list: List[str]


def require_collection_token(authorization: str | None = Header(default=None)):
    expected = os.environ.get("COLLECTIONS_TOKEN", "")
    if not expected:
        raise HTTPException(
            status_code=503,
            detail="公开集合管理未配置：请在服务环境中设置 COLLECTIONS_TOKEN。",
        )
    scheme, separator, supplied = (authorization or "").partition(" ")
    if (
        not separator
        or scheme.lower() != "bearer"
        or not hmac.compare_digest(supplied.strip(), expected)
    ):
        raise HTTPException(status_code=401, detail="管理 Token 无效。")


def normalize_public_collection(payload: PublicCollectionRequest):
    name = payload.name.strip()
    if not name:
        raise HTTPException(status_code=422, detail="集合名称不能为空。")
    description = payload.description.strip()
    uid_list = list(dict.fromkeys(payload.uid_list))
    if not uid_list:
        raise HTTPException(status_code=422, detail="集合至少需要包含一条肯定句。")
    invalid = [uid for uid in uid_list if uid not in uids]
    if invalid:
        raise HTTPException(
            status_code=422,
            detail=f"集合包含 {len(invalid)} 个无效 UID。",
        )
    return name, description, uid_list


def call_collection_store(operation, *args):
    try:
        return operation(*args)
    except CollectionStoreError as error:
        raise HTTPException(
            status_code=503,
            detail=f"公开集合存储暂时不可用：{error}",
        ) from error


@app.get(
    "/collections",
    summary="列出公开肯定句集合",
    description="公开读取集合目录，不需要管理 Token。",
)
def list_public_collections():
    return call_collection_store(public_collections.list_collections)


@app.get(
    "/collections/{collection_id}",
    summary="获取公开肯定句集合",
    description="公开读取指定集合及其 UID 列表，不需要管理 Token。",
)
def get_public_collection(collection_id: str):
    result = call_collection_store(public_collections.get_collection, collection_id)
    if result is None:
        raise HTTPException(status_code=404, detail="集合不存在。")
    return result


@app.post(
    "/collections",
    summary="创建公开肯定句集合",
    description="需要 Authorization: Bearer <COLLECTIONS_TOKEN>。",
)
def create_public_collection(
    payload: PublicCollectionRequest,
    _authorized: None = __import__("fastapi").Depends(require_collection_token),
):
    name, description, uid_list = normalize_public_collection(payload)
    return call_collection_store(
        public_collections.create_collection,
        name,
        description,
        uid_list,
    )


@app.put(
    "/collections/{collection_id}",
    summary="更新公开肯定句集合",
    description="需要 Authorization: Bearer <COLLECTIONS_TOKEN>。",
)
def update_public_collection(
    collection_id: str,
    payload: PublicCollectionRequest,
    _authorized: None = __import__("fastapi").Depends(require_collection_token),
):
    name, description, uid_list = normalize_public_collection(payload)
    result = call_collection_store(
        public_collections.update_collection,
        collection_id,
        name,
        description,
        uid_list,
    )
    if result is None:
        raise HTTPException(status_code=404, detail="集合不存在。")
    return result


@app.delete(
    "/collections/{collection_id}",
    summary="删除公开肯定句集合",
    description="需要 Authorization: Bearer <COLLECTIONS_TOKEN>。",
)
def delete_public_collection(
    collection_id: str,
    _authorized: None = __import__("fastapi").Depends(require_collection_token),
):
    deleted = call_collection_store(
        public_collections.delete_collection,
        collection_id,
    )
    if not deleted:
        raise HTTPException(status_code=404, detail="集合不存在。")
    return {"ok": True, "id": collection_id}
