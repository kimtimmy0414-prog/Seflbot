import discord
from discord.ext import commands
import json
import os
import asyncio
from datetime import datetime, timedelta
import secrets
import random
import sys
import requests
import aiohttp
from discord import SyncWebhook, Embed

# ────────────────────────────────────────────────
# 설정 부분 (꼭 수정!)
# ────────────────────────────────────────────────
PREFIX = "!"
YOUR_DISCORD_ID = 1049282   # ← 너의 디스코드 ID (int)로 바꿔
MAX_LICENSES = 100
TOKEN = "MTQ1OTAwMDE2NzM4OTk5MTAxNg"  # ← 반드시 본인 토큰 (Bearer 빼고)

LICENSE_FILE    = "licenses.json"
ACTIVATED_FILE  = "activated.json"
ACCOUNTS_FILE   = "accounts.json"
AUTORESP_FILE   = "autoresp.json"
CUSTOMCMD_FILE  = "customcmds.json"
KEYWORDS_FILE   = "keywords.json"
FOLLOW_FILE     = "follows.json"
COPYCAT_FILE    = "copycat.json"

intents = discord.Intents.all()
intents.message_content = True

bot = commands.Bot(
    command_prefix=PREFIX,
    self_bot=True,
    help_command=None,
    intents=intents
)

# 데이터 로드/저장 함수
def load(file, default=None):
    if default is None: default = {}
    if os.path.exists(file):
        with open(file, "r", encoding="utf-8") as f:
            return json.load(f)
    return default

def save(file, data):
    with open(file, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)

licenses   = load(LICENSE_FILE)
activated  = load(ACTIVATED_FILE)
accounts   = load(ACCOUNTS_FILE, {})
autoresp   = load(AUTORESP_FILE, {})
customcmds = load(CUSTOMCMD_FILE, {})
keywords   = load(KEYWORDS_FILE, {})      # {uid: [키워드들]}
follows    = load(FOLLOW_FILE, {})        # {uid: [팔로우 uid들]}
copycats   = load(COPYCAT_FILE, {})       # {uid: 따라할 uid or None}

user_tracking = {"message_copy": {}, "webhook_monitor": {}}

bot.start_time = datetime.now()

# ────────────────────────────────────────────────
# 라이선스 시스템 (관리자만 생성 가능)
# ────────────────────────────────────────────────
@bot.command(name="라이센스생성")
async def gen_license(ctx, days: int = 30):
    if ctx.author.id != YOUR_DISCORD_ID: return
    if len(licenses) >= MAX_LICENSES:
        return await ctx.send(f"이미 {MAX_LICENSES}개 꽉 참")
    key = secrets.token_hex(16)
    expire = int((datetime.now() + timedelta(days=days)).timestamp())
    licenses[key] = {"expire": expire, "used": False}
    save(LICENSE_FILE, licenses)
    await ctx.send(f"키 생성됨 (만료 {days}일)\n```\n{key}\n```", delete_after=20)

@bot.command(name="인증")
async def activate(ctx, key: str):
    uid = str(ctx.author.id)
    if uid in activated: return await ctx.send("이미 인증됨")
    if key not in licenses or licenses[key]["used"]: return await ctx.send("유효하지 않음")
    if licenses[key]["expire"] < int(datetime.now().timestamp()):
        del licenses[key]
        save(LICENSE_FILE, licenses)
        return await ctx.send("만료됨")
    licenses[key]["used"] = True
    activated[uid] = {"expire": licenses[key]["expire"]}
    save(LICENSE_FILE, licenses)
    save(ACTIVATED_FILE, activated)
    await ctx.send("인증 완료!")

async def license_check(ctx):
    if ctx.author.id == YOUR_DISCORD_ID: return True
    uid = str(ctx.author.id)
    if uid not in activated or activated[uid]["expire"] < int(datetime.now().timestamp()):
        await ctx.send("인증 필요 → !인증 [키]")
        return False
    return True

bot.add_check(license_check)

# ────────────────────────────────────────────────
# 기본 + 웹훅 + 계좌 + 자동응답 + 커맨드 + 메시지 관리 + 사용자추적 (생략 - 이전과 동일)
# ... (공간 절약 위해 생략. 실제로는 이전에 준 코드 그대로 복붙해서 붙여넣기)

# ────────────────────────────────────────────────
# 새로 추가된 기능들 (알림 & 유틸 등)
# ────────────────────────────────────────────────
@bot.command(name="키워드추가")
async def 키워드추가(ctx, *, keyword: str):
    uid = str(ctx.author.id)
    keywords.setdefault(uid, []).append(keyword)
    save(KEYWORDS_FILE, keywords)
    await ctx.send(f"'{keyword}' 추가됨")

@bot.command(name="키워드삭제")
async def 키워드삭제(ctx, *, keyword: str):
    uid = str(ctx.author.id)
    if uid in keywords and keyword in keywords[uid]:
        keywords[uid].remove(keyword)
        save(KEYWORDS_FILE, keywords)
        await ctx.send("삭제됨")
    else:
        await ctx.send("없음")

@bot.command(name="키워드목록")
async def 키워드목록(ctx):
    uid = str(ctx.author.id)
    kws = keywords.get(uid, [])
    await ctx.send("키워드 목록:\n" + ("\n".join(kws) or "없음"))

@bot.command(name="팔로우")
async def 팔로우(ctx, member: discord.Member):
    uid, tid = str(ctx.author.id), str(member.id)
    follows.setdefault(uid, []).append(tid)
    save(FOLLOW_FILE, follows)
    await ctx.send(f"{member} 팔로우 시작")

@bot.command(name="언팔로우")
async def 언팔로우(ctx, member: discord.Member):
    uid, tid = str(ctx.author.id), str(member.id)
    if uid in follows and tid in follows[uid]:
        follows[uid].remove(tid)
        save(FOLLOW_FILE, follows)
        await ctx.send("팔로우 해제")
    else:
        await ctx.send("팔로우 중 아님")

@bot.command(name="팔로우목록")
async def 팔로우목록(ctx):
    uid = str(ctx.author.id)
    lst = follows.get(uid, [])
    if not lst: return await ctx.send("팔로우 없음")
    names = []
    for tid in lst:
        try: u = await bot.fetch_user(int(tid)); names.append(str(u))
        except: names.append(f"ID {tid}")
    await ctx.send("팔로우 목록:\n" + "\n".join(names))

@bot.command(name="copycat")
async def copycat(ctx, mode: str, member: discord.Member = None):
    uid = str(ctx.author.id)
    mode = mode.upper()
    if mode == "ON":
        if not member: return await ctx.send("!copycat ON @유저")
        copycats[uid] = str(member.id)
        save(COPYCAT_FILE, copycats)
        await ctx.send("따라하기 ON")
    elif mode == "OFF":
        copycats.pop(uid, None)
        save(COPYCAT_FILE, copycats)
        await ctx.send("따라하기 OFF")

@bot.command(name="계산")
async def 계산(ctx, *, expr: str):
    try:
        res = eval(expr, {"__builtins__": {}}, {})
        await ctx.send(f"{expr} = **{res}**")
    except Exception as e:
        await ctx.send(f"오류: {e}")

@bot.command(name="선택")
async def 선택(ctx, *, options: str):
    opts = [o.strip() for o in options.split("|") if o.strip()]
    if not opts: return await ctx.send("옵션|옵션 형식으로")
    await ctx.send(f"→ **{random.choice(opts)}**")

@bot.command(name="주사위")
async def 주사위(ctx, n: int = 6):
    await ctx.send(f"🎲 **{random.randint(1, n)}**")

@bot.command(name="동전")
async def 동전(ctx):
    await ctx.send(f"🪙 **{random.choice(['앞면', '뒷면'])}**")

@bot.command(name="타이머")
async def 타이머(ctx, sec: int):
    sec = min(sec, 3600)
    await ctx.send(f"{sec}초 타이머 시작!")
    await asyncio.sleep(sec)
    await ctx.send(f"{ctx.author.mention} 끝!")

@bot.command(name="유저정보")
async def 유저정보(ctx, member: discord.Member = None):
    m = member or ctx.author
    e = Embed(title=str(m), color=m.color)
    e.set_thumbnail(url=m.display_avatar.url)
    e.add_field(name="ID", value=m.id)
    e.add_field(name="생성일", value=m.created_at.strftime("%Y-%m-%d"))
    await ctx.send(embed=e)

@bot.command(name="아바타")
async def 아바타(ctx, member: discord.Member = None):
    m = member or ctx.author
    await ctx.send(m.display_avatar.url)

@bot.command(name="레니") async def 레니(ctx): await ctx.send("( ͡° ͜ʖ ͡°)")
@bot.command(name="쉬러그") async def 쉬러그(ctx): await ctx.send(r"¯\_(ツ)_/¯")
@bot.command(name="뒤집기") async def 뒤집기(ctx): await ctx.send("(╯°□°)╯︵ ┻━┻")
@bot.command(name="바로세우기") async def 바로세우기(ctx): await ctx.send("┬─┬ノ( º _ ºノ)")

@bot.command(name="pingweb")
async def pingweb(ctx, url: str):
    if not url.startswith("http"): url = "https://" + url
    try:
        async with aiohttp.ClientSession() as s:
            async with s.get(url, timeout=5) as r:
                await ctx.send(f"{url} → {r.status} ({'온라인' if r.status < 400 else '문제 있음'})")
    except Exception as e:
        await ctx.send(f"실패: {e}")

@bot.command(name="반응")
async def 반응(ctx, mid: int, *, emojis: str):
    try:
        msg = await ctx.fetch_message(mid)
        for e in emojis.split():
            await msg.add_reaction(e.strip())
        await ctx.send("반응 추가", delete_after=5)
    except:
        await ctx.send("실패")

@bot.command(name="가짜토큰")
async def 가짜토큰(ctx):
    fake = "MTA" + "".join(random.choices("ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_.", k=68))
    await ctx.send(f"```\n{fake}\n```")

@bot.command(name="hypesquad")
async def hypesquad(ctx, house: str):
    await ctx.send("**경고** HypeSquad 강제 변경은 2025년 이후 거의 막혔고 계정 밴 확률 매우 높음\n실행 안 함 추천")

# ────────────────────────────────────────────────
# on_message (키워드/팔로우/copycat 처리)
# ────────────────────────────────────────────────
@bot.event
async def on_message(message):
    if message.author.bot: return
    uid = str(message.author.id)
    lower = message.content.lower()

    # 키워드 알림 → DM
    for own, klist in keywords.items():
        if any(k.lower() in lower for k in klist):
            try:
                u = await bot.fetch_user(int(own))
                await u.send(f"키워드 감지!\n{message.author}: {message.content}\n{message.jump_url}")
            except:
                pass

    # copycat
    if uid in copycats and copycats[uid]:
        await message.channel.send(message.content)

    # 팔로우 DM 복사
    for own, flist in follows.items():
        if uid in flist:
            try:
                u = await bot.fetch_user(int(own))
                await u.send(f"[{message.author}] {message.content}\n{message.jump_url}")
            except:
                pass

    await bot.process_commands(message)

@bot.event
async def on_ready():
    print(f"{bot.user} 준비됨 | prefix: {PREFIX}")

bot.run(TOKEN, bot=false)