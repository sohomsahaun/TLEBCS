from os import environ


import io
import gi
import os
import html
import time
import math
import json
import cairo
import requests
import asyncio
import discord
import selfcord
import datetime

gi.require_version("Pango", "1.0")
gi.require_version("PangoCairo", "1.0")
from gi.repository import Pango, PangoCairo

from mee6_py_api import API
from discord.ext import commands, tasks

from tle.util.bcs_tools import vjudge_scraper
from tle.util import codeforces_common as cf_common
from tle.constants import TLE_ADMIN, TLE_MODERATOR, ALLOWED_ROLES

from tle.util.db import xp_db, vjudge_db, league_db

GUILD_ID = int(environ.get("GUILD_ID"))
GIFT_ROLE = environ.get("GIFT_ROLE", "Gifter")
REP_BOT_ID = int(environ.get("REP_BOT_ID"))
SELFBOT_TOKEN = environ.get("SELFBOT_TOKEN")
MOD_CHANNEL_ID = int(environ.get("MOD_CHANNEL_ID"))
BYTECOIN_CHANNEL_ID = int(environ.get("BYTECOIN_CHANNEL_ID"))
BCS_PRIZES_CHANNEL_ID = int(
    environ.get(
        "BCS_PRIZES_CHANNEL_ID",
    )
)
TOTAL_BYTECOINS_CHANNEL_ID = int(environ.get("TOTAL_BYTECOINS_CHANNEL_ID", 0))
BYTECOIN_VALUE_CHANNEL_ID = int(environ.get("BYTECOIN_VALUE_CHANNEL_ID", 0))
LEAGUE_SEASON_CHANNEL_ID = int(environ.get("LEAGUE_SEASON_CHANNEL_ID", 0))

last_role = {}
xp_role_map = {}
bytecoin_role_map = {}


def rating_to_color(rating):
    """returns (r, g, b) pixels values corresponding to rating"""
    # TODO: Integrate these colors with the ranks in codeforces_api.py
    BLACK = (10, 10, 10)
    RED = (255, 20, 20)
    BLUE = (0, 0, 200)
    GREEN = (0, 140, 0)
    ORANGE = (250, 140, 30)
    PURPLE = (160, 0, 120)
    CYAN = (0, 165, 170)
    GREY = (70, 70, 70)
    if rating is None or rating == "N/A":
        return BLACK
    if rating < 1200:
        return GREY
    if rating < 1400:
        return GREEN
    if rating < 1600:
        return CYAN
    if rating < 1900:
        return BLUE
    if rating < 2100:
        return PURPLE
    if rating < 2400:
        return ORANGE
    return RED


def get_leaderboard_image(rankings):
    """return PIL image for rankings"""
    SMOKE_WHITE = (250, 250, 250)
    BLACK = (0, 0, 0)

    DISCORD_GRAY = (0.212, 0.244, 0.247)

    ROW_COLORS = ((0.95, 0.95, 0.95), (0.9, 0.9, 0.9))

    WIDTH = 900
    HEIGHT = 800
    BORDER_MARGIN = 20
    COLUMN_MARGIN = 10
    HEADER_SPACING = 1.25
    WIDTH_RANK = 0.08 * WIDTH
    WIDTH_NAME = 0.42 * WIDTH
    WIDTH_UNIVERSITY = 0.25 * WIDTH
    LINE_HEIGHT = (HEIGHT - 2 * BORDER_MARGIN) / (15 + HEADER_SPACING)

    # Cairo+Pango setup
    surface = cairo.ImageSurface(cairo.FORMAT_ARGB32, WIDTH, HEIGHT)
    context = cairo.Context(surface)
    context.set_line_width(1)
    context.set_source_rgb(*DISCORD_GRAY)
    context.rectangle(0, 0, WIDTH, HEIGHT)
    context.fill()
    layout = PangoCairo.create_layout(context)
    layout.set_font_description(
        Pango.font_description_from_string(",".join(FONTS) + " 20")
    )
    layout.set_ellipsize(Pango.EllipsizeMode.END)

    def draw_bg(y, color_index):
        nxty = y + LINE_HEIGHT

        # Simple
        context.move_to(BORDER_MARGIN, y)
        context.line_to(WIDTH, y)
        context.line_to(WIDTH, nxty)
        context.line_to(0, nxty)
        context.set_source_rgb(*ROW_COLORS[color_index])
        context.fill()

    def draw_row(pos, username, uni, rating, color, y, bold=False):
        context.set_source_rgb(*[x / 255.0 for x in color])

        if uni is None:
            uni = "N/A"
        context.move_to(BORDER_MARGIN, y)

        def draw(text, width=-1):
            text = html.escape(text)
            if bold:
                text = f"<b>{text}</b>"
            layout.set_width((width - COLUMN_MARGIN) * 1000)  # pixel = 1000 pango units
            layout.set_markup(text, -1)
            PangoCairo.show_layout(context, layout)
            context.rel_move_to(width, 0)

        draw(pos, WIDTH_RANK)
        draw(username, WIDTH_NAME)
        draw(uni, WIDTH_UNIVERSITY)
        draw(rating)

    #

    y = BORDER_MARGIN

    # draw header
    draw_row("#", "Name", "University", "Points", SMOKE_WHITE, y, bold=True)
    y += LINE_HEIGHT * HEADER_SPACING

    rankings = rankings[:15]
    for i, (pos, name, uni, rating, score) in enumerate(rankings):
        color = rating_to_color(rating)
        draw_bg(y, i % 2)
        draw_row(
            str(pos),
            f'{name} ({rating if rating else "N/A"})',
            uni,
            str(score),
            color,
            y,
        )
        if rating and rating >= 3000:  # nutella
            draw_row("", name[0], uni[0], "", BLACK, y)
        y += LINE_HEIGHT

    image_data = io.BytesIO()
    surface.write_to_png(image_data)
    image_data.seek(0)
    discord_file = discord.File(image_data, filename="leaderboard.png")
    return discord_file


FONTS = [
    "Noto Sans",
    "Noto Sans CJK JP",
    "Noto Sans CJK SC",
    "Noto Sans CJK TC",
    "Noto Sans CJK HK",
    "Noto Sans CJK KR",
]


class BCS(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.selfbot = selfcord.Client()
        self.bot.selfbot = self.selfbot
        self.first = True
        self.league_first = True

        async def sos(bot, exception):
            mod_channel = bot.get_channel(MOD_CHANNEL_ID)
            await mod_channel.send(f"```{str(exception)}```")

        self.bot.sos = sos

    async def _init_roles(self):
        guild = self.bot.get_guild(GUILD_ID)
        roles = await guild.fetch_roles()

        # - Elon Musk (if you have >= 2000 bytecoins)
        # - Jeff Bezos (>= 1000 bytecoins)
        # - Bill Gates (>= 500 bytecoins)
        # - Mark Zuckerberg (>= 250 bytecoins)
        # - Warren Buffett (>= 100 bytecoins)
        # - BCS Preliminary (>= Level 10)
        # - BCS Written (>= Level 15)
        # - BCS Cadre (>= Level 20)

        for role in roles:
            if role.name.startswith("Warren Buffet"):
                bytecoin_role_map[100] = role
            if role.name.startswith("Mark Zuckerberg"):
                bytecoin_role_map[250] = role
            if role.name.startswith("Bill Gates"):
                bytecoin_role_map[500] = role
            if role.name.startswith("Jeff Bezos"):
                bytecoin_role_map[1000] = role
            if role.name.startswith("Elon Musk"):
                bytecoin_role_map[2000] = role
            if role.name.startswith("BCS Preliminary"):
                xp_role_map[10] = role
            if role.name.startswith("BCS Written"):
                xp_role_map[15] = role
            if role.name.startswith("BCS Cadre"):
                xp_role_map[20] = role

        # for key in sorted(bytecoin_role_map.keys()):
        #     print(f"{key}: {bytecoin_role_map[key]}")

    async def _get_bytecoin_role(self, bytecoins: int):
        role = None

        for key in sorted(bytecoin_role_map.keys(), reverse=True):
            if bytecoins >= key:
                role = bytecoin_role_map[key]
                break
        return role

    async def _get_xp_role(self, xp: int):
        role = None
        for key in sorted(xp_role_map.keys(), reverse=True):
            if xp >= key:
                role = xp_role_map[key]
                break
        return role

    @commands.Cog.listener()
    async def on_ready(self):
        asyncio.create_task(self.selfbot.start(SELFBOT_TOKEN))
        await self.selfbot.wait_until_ready()

        print(self.selfbot.user.name)
        await self._init_roles()
        guild = self.bot.get_guild(GUILD_ID)
        members = await guild.fetch_members().flatten()

        for member in members:
            if member.bot:
                continue

            now_role = None
            for role in member.roles:
                if role in bytecoin_role_map.values():
                    now_role = role
                    break
            if now_role is not None:
                last_role[member.id] = now_role

        self.backup_yagpdb.start()
        self.update_xp_roles.start()
        self.update_total_coins.start()
        self.populate_contestants.start()

    @commands.Cog.listener()
    async def on_message(self, message):
        if message.guild.id != GUILD_ID:
            return
        if message.content.startswith("-setrep") or message.content.startswith(
            "-giverep"
        ):
            user_id = message.content.split(" ")[1]
            user_id = int(user_id.strip("<@!>"))

            user = self.bot.get_user(user_id)
            await asyncio.sleep(2)
            await self._get_user_bytecoins(user)
            return

        # Message from YAGPDB
        if message.author.id != REP_BOT_ID:
            return
        if not message.content.startswith("**"):
            return

        res = message.content.split("**")

        guild = self.bot.get_guild(GUILD_ID)
        member = discord.utils.get(guild.members, name=res[1].strip())

        if member is None:
            return

        bytecoins = int(res[3].strip())
        role = await self._get_bytecoin_role(bytecoins)

        await member.remove_roles(*bytecoin_role_map.values())

        if role == None:
            return
        try:
            await member.add_roles(role)
            print("Bytecoin role updated for", member.name)

            if member.id in last_role and last_role[member.id] == role:
                return

            last_role[member.id] = role

            channel = self.bot.get_channel(BYTECOIN_CHANNEL_ID)
            gang = role.name.split("(")[1].split(")")[0]
            text = f"Congratulations to {member.mention} for joining the {gang} and claiming the {role.mention} role. {member.name}'s current bytecoins are {bytecoins}."
            await channel.send(text)
        except Exception as e:
            print(e)

    @commands.Cog.listener()
    async def on_member_update(self, before, after):
        await self.single_user_update(after)

    @commands.Cog.listener()
    async def on_user_update(self, before, after):
        guild = self.bot.get_guild(GUILD_ID)
        member = discord.utils.get(guild.members, id=before.id)
        if member is None:
            return
        await self.single_user_update(member)

    @commands.Cog.listener()
    async def on_member_join(self, member):
        await self.single_user_update(member)

    @commands.group(brief="BCS commands", invoke_without_command=True)
    async def bcs(self, ctx):
        """All the custom commands for BCS"""
        await ctx.send_help(ctx.command)

    @bcs.command(brief="hi")
    async def hello(self, ctx):
        if ctx.guild.id != GUILD_ID:
            return
        channel = self.selfbot.get_channel(ctx.channel.id)
        message = await channel.fetch_message(ctx.message.id)
        # await message
        await message.reply(f"**Hi {ctx.author.mention}**")

    @bcs.command(brief="ranklist")
    async def ranklist(self, ctx, contest_id: int):
        if ctx.guild.id != GUILD_ID:
            return

        class EmptyContext:
            pass

        ctx2 = EmptyContext()
        ctx2.channel = ctx.channel
        ctx2.guild = ctx.guild

        cmd = self.bot.get_command("ranklist")
        await cmd.__call__(ctx2, contest_id)

    @commands.has_role("Bot Mod")
    @bcs.command(brief="Gift bytecoins to top 3")
    async def contest_update(self, ctx, contest_id: int, *, contest_name):
        if ctx.guild.id != GUILD_ID:
            return
        # Official standings only: Codeforces no longer serves unofficial standings
        # for regular contests via the API.
        url = f"https://codeforces.com/api/contest.standings?contestId={contest_id}"
        res = requests.get(url).json()
        if res.get("status") != "OK":
            raise commands.CommandError(f"Codeforces API error: {res.get('comment')}")

        coders = cf_common.user_db.get_handles_for_guild(ctx.guild.id)
        handle_to_id = {}

        for coder in coders:
            handle_to_id[coder[1]] = coder[0]

        rank = {}
        participated = []
        grifters = []
        id_to_handle = {}
        rankcount = 0
        for coder in res["result"]["rows"]:
            if coder["party"]["participantType"] not in [
                "CONTESTANT",
                "OUT_OF_COMPETITION",
            ]:
                continue
            if coder["party"]["ghost"]:
                continue
            rankcount += 1
            if coder["party"]["members"][0]["handle"] not in handle_to_id:
                continue
            handle = coder["party"]["members"][0]["handle"]
            participated.append(handle_to_id[handle])
            rank[participated[-1]] = rankcount
            id_to_handle[participated[-1]] = handle
            if coder["party"]["participantType"] == "CONTESTANT":
                grifters.append(handle_to_id[handle])

        await self.cf_update(participated, rank, contest_id, contest_name)

        participated = grifters
        mod_channel = self.bot.get_channel(MOD_CHANNEL_ID)

        winners = (
            5
            if (
                all(x in contest_name.lower() for x in ["div. 1", "div. 2"])
                or "global" in contest_name.lower()
            )
            else 3
        )
        print(winners)
        title = f"Top {winners} - {contest_name} - {contest_id}"

        add_bytecoins = [35, 30, 25, 20, 15] if winners == 5 else [30, 25, 20]
        description = f"**Congratulations** to the winners of {contest_name}. Here is a small gift from BCS:"
        description += "\n\n"

        mp = dict()
        for i in range(3):
            url = f"https://yagpdb.xyz/api/{GUILD_ID}/reputation/leaderboard?limit=100&offset={i*100}"
            top_users = requests.get(url).json()
            for user in top_users:
                mp[user["user_id"]] = user["points"]
            await asyncio.sleep(1)

        self_mod_channel = self.selfbot.get_channel(MOD_CHANNEL_ID)
        count = 0

        prized = []
        for i in range(len(participated)):
            if count >= winners:
                break

            member = mod_channel.guild.get_member(participated[i])
            if member is None:
                continue
            # if not any(role.id in ALLOWED_ROLES for role in member.roles):
            #     continue

            now_points = mp[participated[i]] if participated[i] in mp else 0
            now = f"{count+1}. {id_to_handle[participated[i]]} ({rank[participated[i]]}) - {member.mention}"
            now += f" => **+{add_bytecoins[count]} bytecoins**\n"

            new_points = now_points + add_bytecoins[count]
            await self_mod_channel.send(f"-setrep {member.mention} {new_points}")
            await asyncio.sleep(5)

            description += now
            count += 1
            prized.append(member)

        embed = discord.Embed(title=title, description=description, color=0x00FF00)
        channel = self.bot.get_channel(BCS_PRIZES_CHANNEL_ID)

        await channel.send(embed=embed)

        # for member in prized:
        #     await self._get_user_bytecoins(member)
        #     await asyncio.sleep(2.5)

    @commands.has_role("Bot Mod")
    @bcs.command(brief="Test contest update")
    async def contest_update2(self, ctx, contest_id: int, *, contest_name):
        if ctx.guild.id != GUILD_ID:
            return
        # Official standings only.
        url = f"https://codeforces.com/api/contest.standings?contestId={contest_id}"
        res = requests.get(url).json()
        if res.get("status") != "OK":
            raise commands.CommandError(f"Codeforces API error: {res.get('comment')}")

        coders = cf_common.user_db.get_handles_for_guild(ctx.guild.id)
        handle_to_id = {}

        for coder in coders:
            handle_to_id[coder[1]] = coder[0]

        rank = {}
        participated = []
        grifters = []
        id_to_handle = {}
        rankcount = 0
        for coder in res["result"]["rows"]:
            if coder["party"]["participantType"] not in [
                "CONTESTANT",
                "OUT_OF_COMPETITION",
            ]:
                continue
            if coder["party"]["ghost"]:
                continue
            rankcount += 1
            if coder["party"]["members"][0]["handle"] not in handle_to_id:
                continue
            handle = coder["party"]["members"][0]["handle"]
            participated.append(handle_to_id[handle])
            rank[participated[-1]] = rankcount
            id_to_handle[participated[-1]] = handle

        await self.cf_update(participated, rank, contest_id, contest_name)

    async def _get_user_bytecoins(self, member: discord.Member):
        channel = self.selfbot.get_channel(MOD_CHANNEL_ID)

        await channel.send(f"-rep {member.mention}")

        def check(message):
            if message.author.id != REP_BOT_ID:
                return False

            res = message.content.split("**")
            if len(res) < 4 or res[3].strip().isdigit() == False:
                return False

            name = res[1].strip()
            return message.channel.id == channel.id and name == member.name

        msg = await self.bot.wait_for("message", check=check)

        res = msg.content.split("**")
        bytecoins = int(res[3].strip())
        await asyncio.sleep(1.5)
        return bytecoins

    @commands.has_any_role(TLE_ADMIN, TLE_MODERATOR, GIFT_ROLE)
    @bcs.command(brief="setrep but with bot")
    async def gift(self, ctx, member: discord.Member, amount: int):
        if ctx.guild.id != GUILD_ID:
            return
        """Gives a member a certain amount of rep"""

        if abs(amount) > 100:
            await ctx.send(f"amount must be an integer in range [-100, 100]")
            return

        bytecoins = await self._get_user_bytecoins(member)

        if -amount > bytecoins:
            await ctx.send(f"{member} has only {bytecoins} bytecoins")
            return

        # print(name, bytecoins, rank)
        channel = self.selfbot.get_channel(MOD_CHANNEL_ID)

        await channel.send(f"-setrep {member.mention} {bytecoins + amount}")
        try:
            await ctx.send(
                f"**{member.mention} has been given {amount} bytecoins and now has {bytecoins + amount} bytecoins**"
            )
        except AttributeError:
            # means this has been sent from contest_update
            pass
        await self._get_user_bytecoins(member)

    async def _gift(
        self, channel: discord.TextChannel, member: discord.Member, amount: int
    ):
        cmd = self.bot.get_command("bcs gift")
        await cmd.__call__(channel, member, amount)

    @commands.has_any_role(TLE_ADMIN, TLE_MODERATOR, GIFT_ROLE)
    @bcs.command(brief="gift for collaborative contests")
    async def giftcc(self, ctx, *, cmd_txt):
        if ctx.guild.id != GUILD_ID:
            return
        parsed = cmd_txt.split()
        if len(parsed) != 4:
            await ctx.send(
                f"Invalid command format. Use `bcs giftcc <@member1> <@member2> <@member3> <amount>`"
            )
            return

        member1 = None
        member2 = None
        member3 = None

        try:
            user_id1 = (
                (parsed[0][3:-1] if parsed[0][2] == "!" else parsed[0][2:-1])
                if parsed[0][1] == "@"
                else parsed[0]
            )
            user_id2 = (
                (parsed[1][3:-1] if parsed[1][2] == "!" else parsed[1][2:-1])
                if parsed[1][1] == "@"
                else parsed[1]
            )
            user_id3 = (
                (parsed[2][3:-1] if parsed[2][2] == "!" else parsed[2][2:-1])
                if parsed[2][1] == "@"
                else parsed[2]
            )

            user_id1 = int(user_id1) if user_id1.isdigit() else user_id1
            user_id2 = int(user_id2) if user_id2.isdigit() else user_id2
            user_id3 = int(user_id3) if user_id3.isdigit() else user_id3

            member1 = ctx.guild.get_member(user_id1)
            member2 = ctx.guild.get_member(user_id2)
            member3 = ctx.guild.get_member(user_id3)
            amount = int(parsed[3])

        except Exception as e:
            print(e)
            await ctx.send(
                f"Invalid command format. Use `bcs giftcc <@member1> <@member2> <@member3> <amount>`"
            )
            return

        count = 0
        if member1 != None:
            count += 1
        if member2 != None:
            count += 1
        if member3 != None:
            count += 1

        amount1 = min(40, amount // count)
        amount2 = min(35, amount // count)
        amount3 = min(30, amount // count)

        if member1 != None:
            await self._gift(ctx.channel, member1, amount1)
        await asyncio.sleep(1)
        if member2 != None:
            await self._gift(ctx.channel, member2, amount2)
        await asyncio.sleep(1)
        if member3 != None:
            await self._gift(ctx.channel, member3, amount3)

    @commands.has_any_role(TLE_ADMIN, TLE_MODERATOR, GIFT_ROLE)
    @bcs.command(brief="gift for collaborative contests")
    async def giftssc(self, ctx, *, cmd_txt):
        if ctx.guild.id != GUILD_ID:
            return
        parsed = cmd_txt.split()
        if len(parsed) != 3:
            await ctx.send(
                f"Invalid command format. Use `bcs giftssc <@member1> <@member2> <@member3>`"
            )
            return

        member1 = None
        member2 = None
        member3 = None

        try:
            user_id1 = (
                (parsed[0][3:-1] if parsed[0][2] == "!" else parsed[0][2:-1])
                if parsed[0][1] == "@"
                else parsed[0]
            )
            user_id2 = (
                (parsed[1][3:-1] if parsed[1][2] == "!" else parsed[1][2:-1])
                if parsed[1][1] == "@"
                else parsed[1]
            )
            user_id3 = (
                (parsed[2][3:-1] if parsed[2][2] == "!" else parsed[2][2:-1])
                if parsed[2][1] == "@"
                else parsed[2]
            )

            user_id1 = int(user_id1) if user_id1.isdigit() else user_id1
            user_id2 = int(user_id2) if user_id2.isdigit() else user_id2
            user_id3 = int(user_id3) if user_id3.isdigit() else user_id3

            member1 = ctx.guild.get_member(user_id1)
            member2 = ctx.guild.get_member(user_id2)
            member3 = ctx.guild.get_member(user_id3)

        except Exception as e:
            print(e)
            await ctx.send(
                f"Invalid command format. Use `bcs giftssc <@member1> <@member2> <@member3> <amount>`"
            )
            return

        if member1 != None:
            await self._gift(ctx.channel, member1, 25)
        await asyncio.sleep(1)
        if member2 != None:
            await self._gift(ctx.channel, member2, 20)
        await asyncio.sleep(1)
        if member3 != None:
            await self._gift(ctx.channel, member3, 15)

    @commands.has_any_role(TLE_ADMIN, TLE_MODERATOR, "Contest Manager")
    @bcs.command(brief="add vjudge ssc ranklist to league")
    async def update_ssc_result(self, ctx, contest_id: int, *, exclude: str = ""):
        if ctx.guild.id != GUILD_ID:
            return
        result, contest_name = await vjudge_scraper(contest_id)
        contest_url = f"https://vjudge.net/contest/{contest_id}"

        try:
            excluded = [x.strip() for x in exclude.split(",")]
        except:
            await ctx.send(
                "Invalid excluded list. Use `;bcs update_ssc_result <contest_id> user_name1, user_name2, ...`"
            )
            return

        excluded = [x for x in excluded if x != ""]
        result, title = await vjudge_scraper(contest_id)
        good_participants = []
        excluded_count = 0
        for user in result:
            if result[user]["username"] in excluded:
                excluded_count += 1
            else:
                good_participants.append(result[user])

        result = good_participants
        for i, user in enumerate(result):
            user["rank"] = i + 1

        id = await league_db.add_contest(
            contest_id, "VJudge", contest_name, contest_url
        )

        arank = 0
        batch = []
        for user in result:
            user_id = await vjudge_db.get_id_from_vjudge_handle(user["username"])

            if user_id == None:
                continue

            arank += 1
            add = math.ceil(1000.0 / (arank + 4))
            batch.append((user_id, id, user["rank"], add))
        league = await league_db.get_current_season("BPL")
        await league_db.add_contest_results(batch, league["season"], league["type"])

        title = f"UPDATED - SSC - {contest_id}"
        description = f"**Total valid participants:** {len(result)}\n"
        description += f"**Total excluded participants:** {excluded_count}\n"
        description += f"**Updated for:** {arank} participants\n"

        await ctx.send(
            embed=discord.Embed(title=title, description=description, color=0x00FF00)
        )

    @commands.group(brief="Vjudge commands", invoke_without_command=True)
    async def vjudge(self, ctx):
        await ctx.send_help(ctx.command)

    @vjudge.command(brief="identify vjudge handle")
    async def identify(self, ctx, handle: str):
        if ctx.guild.id != GUILD_ID:
            return
        user = await vjudge_db.get_vjudge_user(ctx.author.id)
        if user is not None:
            await ctx.send(
                f"**Your vjudge handle is already set to `{user[1]}`**\nContact Admin to change your handle"
            )
            return

        other_user = await vjudge_db.get_id_from_vjudge_handle(handle)
        if other_user is not None:
            await ctx.send(
                f"**The handle `{handle}` is already taken by {self.bot.get_user(other_user)}**"
            )
            return

        await vjudge_db.add_vjudge_user(ctx.author.id, handle)
        await ctx.send(
            f"**{ctx.author.mention} your vjudge handle has been set to `{handle}`**"
        )
        await self.single_user_update(ctx.author)

    @vjudge.command(brief="get vjudge handle")
    async def get_handle(self, ctx, member: discord.Member):
        if ctx.guild.id != GUILD_ID:
            return
        user = await vjudge_db.get_vjudge_handle_from_id(member.id)
        if user is None:
            await ctx.send(f"**Vjudge handle not set for {member.mention}**")
            return

        await ctx.send(f"**{member.mention}'s vjudge handle is `{user}`**")

    @vjudge.command(brief="get discord id from vjudge handle")
    async def get_id(self, ctx, handle: str):
        if ctx.guild.id != GUILD_ID:
            return
        user_id = await vjudge_db.get_id_from_vjudge_handle(handle)
        if user_id is None:
            await ctx.send(f"**Vjudge handle `{handle}` not found**")
            return

        user = await ctx.guild.fetch_member(user_id)
        await ctx.send(f"**`{handle}`'s discord id is {user.mention}**")

    @commands.has_any_role(TLE_ADMIN, TLE_MODERATOR)
    @vjudge.command(brief="set vjudge handle for user")
    async def set_handle(self, ctx, member: discord.Member, handle: str):
        if ctx.guild.id != GUILD_ID:
            return
        user = await vjudge_db.get_vjudge_user(member.id)

        other_user = await vjudge_db.get_id_from_vjudge_handle(handle)
        if other_user is not None and other_user != member.id:
            await ctx.send(
                f"**The handle `{handle}` is already taken by {self.bot.get_user(other_user)}**"
            )
            return

        if user is not None:
            await vjudge_db.remove_vjudge_user(member.id)

        await vjudge_db.add_vjudge_user(member.id, handle)
        await ctx.send(
            f"**{member.mention}'s vjudge handle has been set to `{handle}`**"
        )

    @commands.has_any_role(TLE_ADMIN, TLE_MODERATOR)
    @vjudge.command(brief="remove vjudge handle for user")
    async def remove_handle(self, ctx, member: discord.Member):
        if ctx.guild.id != GUILD_ID:
            return
        user = await vjudge_db.get_vjudge_user(member.id)
        if user is None:
            await ctx.send(f"**Vjudge handle not set for {member.mention}**")
            return

        await vjudge_db.remove_vjudge_user(member.id)
        await ctx.send(f"**{member.mention}'s vjudge handle has been removed**")

    async def _get_bytecoin_value(self):
        bytecoin_value_channel = self.bot.get_channel(BYTECOIN_VALUE_CHANNEL_ID)
        name = bytecoin_value_channel.name
        value = float(name.split(":")[1].split(" ")[1])
        return value

    async def _total_coins(self):
        channel = self.bot.get_channel(TOTAL_BYTECOINS_CHANNEL_ID)
        if channel is None:
            return

        coins = 0
        mp = dict()
        for i in range(5):
            url = f"https://yagpdb.xyz/api/{GUILD_ID}/reputation/leaderboard?limit=100&offset={i*100}"
            resp = requests.get(url).json()
            for user in resp:
                mp[user["user_id"]] = user["points"]

        for user_id, points in mp.items():
            coins += points

        value = await self._get_bytecoin_value()

        await channel.edit(name=f"TVL: {int(value*coins)} BDT")

    @tasks.loop(minutes=30)
    async def update_total_coins(self):
        await self.bot.wait_until_ready()
        await self._total_coins()

    @tasks.loop(minutes=5)
    async def update_xp_roles(self):
        await self.bot.wait_until_ready()

        mee6API = API(GUILD_ID)
        leaderboard_pages = await mee6API.levels.get_all_leaderboard_pages()

        mp = {}
        for page in leaderboard_pages:
            for player in page["players"]:
                if player["level"] >= 10:
                    mp[int(player["id"])] = player["level"]

        guild = self.bot.get_guild(GUILD_ID)
        if guild is None:
            return

        for member in guild.members:
            if member.bot or member.id not in mp:
                continue

            prev_level = await xp_db.get_level(member.id)
            cur_level = mp[member.id]

            prev_role = await self._get_xp_role(prev_level)
            cur_role = await self._get_xp_role(cur_level)

            if prev_role == cur_role:
                continue

            print(cur_role)

            await member.remove_roles(*xp_role_map.values())
            await member.add_roles(cur_role)

            await xp_db.add_user(member.id, cur_level)

            mod_channel = self.bot.get_channel(MOD_CHANNEL_ID)
            prize_channel = self.bot.get_channel(BCS_PRIZES_CHANNEL_ID)
            text = f"{member.mention} Congratulations on reaching Level {cur_level}. You now have the `{cur_role.name}` role."

            if cur_role.name == "BCS Preliminary":
                amount = 30
            if cur_role.name == "BCS Written":
                amount = 40
            if cur_role.name == "BCS Cadre":
                amount = 50

            text += f" (+{amount} Bytecoins)"
            await prize_channel.send(text)
            await self._gift(mod_channel, member, amount)

    @tasks.loop(hours=24)
    async def backup_yagpdb(self):
        await self.bot.wait_until_ready()
        if self.first is True:
            self.first = False
            return

        mp = dict()

        for i in range(3):
            url = f"https://yagpdb.xyz/api/{GUILD_ID}/reputation/leaderboard?limit=100&offset={i*100}"
            top_users = requests.get(url).json()
            for user in top_users:
                mp[user["user_id"]] = user["points"]
            await asyncio.sleep(3)

        file_name = f"data/backup/backup_{datetime.datetime.now().strftime('%Y-%m-%d_%H-%M-%S')}.json"
        json.dump(mp, open(file_name, "w"))

    #################################################
    ######### LEAGUE AND STUFFS START HERE #########
    #################################################

    @tasks.loop(hours=24)
    async def populate_contestants(self):
        if self.league_first is True:
            self.league_first = False
            return

        print("START")

        guild = self.bot.get_guild(GUILD_ID)
        members = await guild.fetch_members().flatten()
        vjudge_contestants = await vjudge_db.get_all_vjudge_users()

        batch = []
        for member in members:
            if member.bot:
                continue

            role = [role for role in member.roles if role.name in ALLOWED_ROLES]
            uni = role[0].name if len(role) > 0 else None
            name = member.name
            cf_handle = cf_common.user_db.get_handle(member.id, GUILD_ID)
            vjudge_handle = vjudge_contestants.get(member.id, None)
            handle = cf_common.user_db.get_handle(member.id, guild.id)
            if not handle:
                cf_rating = None
            else:
                user = cf_common.user_db.fetch_cf_user(handle)
                cf_rating = user.rating

            if not (uni or cf_handle or vjudge_handle):
                continue

            if not cf_handle:
                cf_handle = "N/A"
            if not vjudge_handle:
                vjudge_handle = "N/A"
            if not uni:
                uni = "N/A"
            if not cf_rating:
                cf_rating = "N/A"
            batch.append((member.id, name, cf_handle, vjudge_handle, uni, cf_rating))

        await league_db.add_contestants(batch)
        print("DONE")

    async def single_user_update(self, member: discord.Member):
        if member.bot:
            return

        guild = self.bot.get_guild(GUILD_ID)
        role = [role for role in member.roles if role.name in ALLOWED_ROLES]
        uni = role[0].name if len(role) > 0 else None
        name = member.name
        cf_handle = cf_common.user_db.get_handle(member.id, GUILD_ID)
        vjudge_handle = await vjudge_db.get_vjudge_handle_from_id(member.id)
        handle = cf_common.user_db.get_handle(member.id, guild.id)
        if not handle:
            cf_rating = None
        else:
            user = cf_common.user_db.fetch_cf_user(handle)
            cf_rating = user.rating

        if not (uni or cf_handle or vjudge_handle):
            return

        if not cf_handle:
            cf_handle = "N/A"
        if not vjudge_handle:
            vjudge_handle = "N/A"
        if not uni:
            uni = "N/A"
        if not cf_rating:
            cf_rating = "N/A"

        await league_db.add_contestant(
            member.id, name, cf_handle, vjudge_handle, uni, cf_rating
        )

    @commands.group(brief="league commands", invoke_without_command=True)
    async def league(self, ctx):
        await ctx.send_help(ctx.command)

    @league.command(brief="start a new league")
    @commands.has_any_role(TLE_ADMIN, TLE_MODERATOR)
    async def new(self, ctx):
        if ctx.guild.id != GUILD_ID:
            return
        await ctx.send("Are you sure you want to start a new league? (y/n)")
        try:
            msg = await self.bot.wait_for(
                "message",
                timeout=30.0,
                check=lambda m: m.author == ctx.author and m.channel == ctx.channel,
            )
        except asyncio.TimeoutError:
            await ctx.send("Timed out.")
            return

        if msg.content.lower() != "y":
            await ctx.send("Aborted.")
            return

        new_season = (await league_db.get_current_season("BPL"))["season"] + 1
        await league_db.start_new_league("BPL", new_season)
        await ctx.send("New league started.")

        channel = self.bot.get_channel(LEAGUE_SEASON_CHANNEL_ID)
        await channel.edit(name=f"BPL Season: {new_season - 3}")

    @league.command(brief="Leaderboard for each season")
    async def leaderboard(self, ctx, season: int = None):
        if ctx.guild.id != GUILD_ID:
            return
        if season is None:
            season = (await league_db.get_current_season("BPL"))["season"]

        # generate the leaderboard
        results = await league_db.get_season_results(season, "BPL")
        contestants = await league_db.get_league_contestants()

        # get the ranklist
        ranklist = results

        # get the role of each contestant
        rolelist = []
        memberlist = []
        guild = self.bot.get_guild(GUILD_ID)

        leaderboard_ranklist = []
        for contestant_id, points, rank in ranklist:
            # if contestant_id not in contestants:
            #     print("missing:", contestant_id, member)
            #     continue
            #  NOT NEEDED, TO BE REMOVED
            name = contestants[contestant_id]["name"]
            uni = contestants[contestant_id]["university"]

            rating = contestants[contestant_id]["cf_rating"]

            leaderboard_ranklist.append((rank, name, uni, rating, points))

        discord_file = get_leaderboard_image(leaderboard_ranklist)
        leaderboard_url = "https://therealbcs.com/bpl?tab=leaderboard"

        embed = discord.Embed(
            title=f"Top 15 - BPL Season {season - 3}",
            description="Full Leaderboard: https://therealbcs.com/bpl?tab=leaderboard",
        )
        # embed.set_author(name=f"Full leaderboard: {leaderboard_url}", url=leaderboard_url)
        embed.set_image(url="attachment://leaderboard.png")
        embed.set_footer(
            text=f"BCS - Bangladesh Competitive Programming Society",
            icon_url="https://cdn.discordapp.com/icons/816054133999665272/14a75ae8ca8f1bcafe6d2f67479d2ad3.webp",
        )

        await ctx.send(file=discord_file, embed=embed)

    @league.command(brief="Show individual rank")
    async def rank(self, ctx: commands.Context, member: discord.Member = None):
        if ctx.guild.id != GUILD_ID:
            return
        if member == None:
            member = ctx.author

        contestant = await league_db.get_contestant(member.id)
        if contestant is None:
            await ctx.send("You are not a contestant.")
            return

        season = (await league_db.get_current_season("BPL"))["season"]
        results = await league_db.get_season_results(season, "BPL")

        rank = 0
        points = -1
        for contestant_id, contestant_points, contestant_rank in results:
            if contestant_id == member.id:
                rank = contestant_rank
                points = contestant_points
                break

        if points == -1:
            points = 0
            rank = len(results) + 1

        title = f"{member}\n"
        description = f"**Rank:** {rank}\n**Points:** {points}\n"
        embed = discord.Embed(title=title, description=description)
        embed.set_footer(text=f"BPL Season {season - 3}")

        await ctx.reply(embed=embed)

    async def cf_update(self, participated, rank, contest_id: int, contest_name):
        print("START CF UPDATE")
        # this id is the incremental id of the contest in the database
        contest_url = f"https://codeforces.com/contest/{contest_id}"
        id = await league_db.add_contest(
            contest_id, "CodeForces", contest_name, contest_url
        )

        ranklist = []

        guild = self.bot.get_guild(GUILD_ID)
        for user_id in participated:
            member = guild.get_member(int(user_id))
            if member is None:
                continue
            ranklist.append(user_id)

        batch = []
        if "div. 3" in contest_name.lower():
            score_ub = 1000.0
            slope = 4
        elif "div. 4" in contest_name.lower():
            score_ub = 500.0
            slope = 4
        else:
            score_ub = 1800.0
            slope = 5

        for i, user_id in enumerate(ranklist):
            points = int(math.ceil(score_ub / (i + 1 + slope)))
            batch.append((user_id, id, rank[user_id], points))

        league = await league_db.get_current_season("BPL")
        await league_db.add_contest_results(batch, league["season"], league["type"])

        print("DONE CF UPDATE")

    async def get_member(self, user_id):
        member = await league_db.get_contestant(user_id)
        name = member["name"]
        cf_handle = member["cf_handle"]
        vjudge_handle = member["vjudge_handle"]
        university = member["university"]
        return name, cf_handle, vjudge_handle, university


def setup(bot):
    bot.add_cog(BCS(bot))
