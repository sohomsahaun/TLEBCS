from os import environ

import math
import json
import requests
import asyncio
import discord
import selfcord
import datetime
from mee6_py_api import API
from discord.ext import commands, tasks

from tle.util.bcs_tools import vjudge_scraper
from tle.util import codeforces_common as cf_common
from tle.constants import TLE_ADMIN, TLE_MODERATOR, ALLOWED_ROLES

import tle.util.db

GUILD_ID = int(environ.get('GUILD_ID'))
GIFT_ROLE = environ.get('GIFT_ROLE', 'Gifter')
REP_BOT_ID = int(environ.get('REP_BOT_ID'))
SELFBOT_TOKEN = environ.get('SELFBOT_TOKEN')
MOD_CHANNEL_ID = int(environ.get('MOD_CHANNEL_ID'))
BYTECOIN_CHANNEL_ID = int(environ.get('BYTECOIN_CHANNEL_ID'))
BCS_PRIZES_CHANNEL_ID = int(environ.get('BCS_PRIZES_CHANNEL_ID',))
TOTAL_BYTECOINS_CHANNEL_ID = int(environ.get('TOTAL_BYTECOINS_CHANNEL_ID', 0))
BYTECOIN_VALUE_CHANNEL_ID = int(environ.get('BYTECOIN_VALUE_CHANNEL_ID', 0))
LEAGUE_SEASON_CHANNEL_ID = int(environ.get('LEAGUE_SEASON_CHANNEL_ID', 0))

last_role = {}
vjudge_db = None
xp_role_map = {}
bytecoin_role_map = {}

class BCS(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.selfbot = selfcord.Client()
        self.bot.selfbot = self.selfbot
        self.first = True
        self.league_first = True
        global vjudge_db, xp_db, league_db
        xp_db = tle.util.db.XPDbConn(tle.constants.XP_DB_FILE_PATH)
        vjudge_db = tle.util.db.VjudgeDbConn(tle.constants.VJUDGE_DB_FILE_PATH)
        league_db = tle.util.db.LeagueDBConn(tle.constants.LEAGUE_DB_FILE_PATH)
        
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
            if role.name.startswith('Warren Buffet'): bytecoin_role_map[100] = role
            if role.name.startswith('Mark Zuckerberg'): bytecoin_role_map[250] = role
            if role.name.startswith('Bill Gates'): bytecoin_role_map[500] = role
            if role.name.startswith('Jeff Bezos'): bytecoin_role_map[1000] = role
            if role.name.startswith('Elon Musk'): bytecoin_role_map[2000] = role
            if role.name.startswith('BCS Preliminary'): xp_role_map[10] = role
            if role.name.startswith('BCS Written'): xp_role_map[15] = role
            if role.name.startswith('BCS Cadre'): xp_role_map[20] = role
        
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
        await asyncio.sleep(10)
        guild = self.bot.get_guild(GUILD_ID)
        members = await guild.fetch_members().flatten()
        
        for member in members:
            if member.bot: continue
            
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
        if message.content.startswith('-setrep') or message.content.startswith('-giverep'):
            user_id = message.content.split(' ')[1]
            user_id = int(user_id.strip('<@!>'))
            
            user = self.bot.get_user(user_id)
            await asyncio.sleep(2)
            await self._get_user_bytecoins(user)
            return
        
        # Message from YAGPDB
        if message.author.id != REP_BOT_ID: return
        if not message.content.startswith("**"): return
        
        res = message.content.split("**")
        
        guild = self.bot.get_guild(GUILD_ID)
        member = discord.utils.get(guild.members, name=res[1].strip())
        
        if member is None: return
        
        bytecoins = int(res[3].strip())
        role = await self._get_bytecoin_role(bytecoins)
        
        await member.remove_roles(*bytecoin_role_map.values())
        
        if role == None: return
        try: 
            await member.add_roles(role)
            print("Bytecoin role updated for", str(member))
            
            if member.id in last_role and last_role[member.id] == role: return
            
            last_role[member.id] = role
            
            channel = self.bot.get_channel(BYTECOIN_CHANNEL_ID)
            gang = role.name.split('(')[1].split(')')[0]
            text = f"Congratulations to {member.mention} for joining the {gang} and claiming the {role.mention} role. {str(member)}'s current bytecoins are {bytecoins}."
            await channel.send(text)
        except Exception as e: print(e)
        
    
    @commands.group(brief='BCS commands', invoke_without_command=True)
    async def bcs(self, ctx):
        """All the custom commands for BCS"""
        await ctx.send_help(ctx.command)
      
        
    @bcs.command(brief='hi')
    async def hello(self, ctx):
        channel = self.selfbot.get_channel(ctx.channel.id)
        message = await channel.fetch_message(ctx.message.id)
        # await message
        await message.reply(f"**Hi {ctx.author.mention}**")
    
    
    @bcs.command(brief='ranklist')
    async def ranklist(self, ctx, contest_id: int):
        class EmptyContext:
            pass
        ctx2 = EmptyContext()
        ctx2.channel = ctx.channel
        ctx2.guild = ctx.guild
        
        cmd = self.bot.get_command('ranklist')
        await cmd.__call__(ctx2, contest_id)
    
    
    @commands.has_role('Bot Mod')
    @bcs.command(brief='Gift bytecoins to top 3')
    async def contest_update(self, ctx, contest_id, *, contest_name):
        url = f'https://codeforces.com/api/contest.ratingChanges?contestId={contest_id}'
        res = requests.get(url).json()
        
        coders = cf_common.user_db.get_handles_for_guild(ctx.guild.id)
        handle_to_id = {}
        
        for coder in coders:
            handle_to_id[coder[1]] = coder[0]
        
        rank = {}
        participated = []
        id_to_handle = {}
        for coder in res['result']:
            if coder['handle'] not in handle_to_id: continue
            participated.append(handle_to_id[coder['handle']])
            rank[participated[-1]] = coder['rank']
            id_to_handle[participated[-1]] = coder['handle']
        
        await self.cf_update(participated, rank, contest_id, contest_name)
        
        mod_channel = self.bot.get_channel(MOD_CHANNEL_ID)
        
        winners = 5 if (all(x in contest_name.lower() for x in ['div. 1', 'div. 2']) or "global" in contest_name.lower()) else 3
        print(winners)
        title = f"Top {winners} - {contest_name} - {contest_id}"
        
        add_bytecoins = [35,30,25,20,15] if winners == 5 else [30,25,20]
        description = f"**Congratulations** to the winners of {contest_name}. Here is a small gift from BCS:"
        description += "\n\n"
        
        mp = dict()
        for i in range(3):
            url = f"https://yagpdb.xyz/api/{GUILD_ID}/reputation/leaderboard?limit=100&offset={i*100}"
            top_users = requests.get(url).json()
            for user in top_users:
                mp[user['user_id']] = user['points']
            await asyncio.sleep(1)
        
        
        self_mod_channel = self.selfbot.get_channel(MOD_CHANNEL_ID)
        count = 0
        
        prized = []
        for i in range(len(participated)):
            if count >= winners: break
            
            member = mod_channel.guild.get_member(participated[i])
            if member is None: continue
            if not any(role.id in ALLOWED_ROLES for role in member.roles): continue
            
            now_points = mp[participated[i]] if participated[i] in mp else 0
            now = f"{count+1}. {id_to_handle[participated[i]]} ({rank[participated[i]]}) - {member.mention}"
            now += f" => **+{add_bytecoins[count]} bytecoins**\n"
            
            new_points = now_points + add_bytecoins[count]
            await self_mod_channel.send(f"-setrep {member.mention} {new_points}")
            await asyncio.sleep(5)
            
            description += now
            count += 1
            prized.append(member)
        
        embed = discord.Embed(title=title, description=description, color=0x00ff00)
        channel = self.bot.get_channel(BCS_PRIZES_CHANNEL_ID)
        
        await channel.send(embed=embed)
        
        # for member in prized:
        #     await self._get_user_bytecoins(member)
        #     await asyncio.sleep(2.5)
    
    @bcs.command(brief="Test contest update")
    async def contest_update2(self, ctx, contest_id, *, contest_name):
        url = f'https://codeforces.com/api/contest.standings?contestId={contest_id}&showUnofficial=true'
        res = requests.get(url).json()
        
        coders = cf_common.user_db.get_handles_for_guild(ctx.guild.id)
        handle_to_id = {}
        
        for coder in coders:
            handle_to_id[coder[1]] = coder[0]
        
        rank = {}
        participated = []
        id_to_handle = {}
        for row in res['result']['rows']:
            handle = row["party"]["members"][0]["handle"]
            if handle not in handle_to_id: continue
            if row["party"]["participantType"] == "VIRTUAL": continue
            participated.append(handle_to_id[handle])
            rank[participated[-1]] = row['rank']
            id_to_handle[participated[-1]] = handle
        
        handles = [id_to_handle[x] for x in participated]
        await self.cf_update(participated, rank, contest_id, contest_name)
    
    
    async def _get_user_bytecoins(self, member: discord.Member):
        channel = self.selfbot.get_channel(MOD_CHANNEL_ID)
        
        await channel.send(f"-rep {member.mention}")
        
        def check(message):
            if message.author.id != REP_BOT_ID: return False
            
            res = message.content.split("**")
            if len(res) < 4 or res[3].strip().isdigit() == False: return False
            
            name = res[1].strip()
            return message.channel.id == channel.id and name == member.name
        
        msg = await self.bot.wait_for('message', check=check)
        
        res = msg.content.split("**")
        bytecoins = int(res[3].strip())
        await asyncio.sleep(1.5)
        return bytecoins
    
    
    @commands.has_any_role(TLE_ADMIN, TLE_MODERATOR, GIFT_ROLE)
    @bcs.command(brief='setrep but with bot')
    async def gift(self, ctx, member: discord.Member, amount: int):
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
            await ctx.send(f"**{member.mention} has been given {amount} bytecoins and now has {bytecoins + amount} bytecoins**")
        except AttributeError:
            # means this has been sent from contest_update
            pass
        await self._get_user_bytecoins(member)
    
    
    async def _gift(self, channel: discord.TextChannel, member: discord.Member, amount: int):
        cmd = self.bot.get_command('bcs gift')
        await cmd.__call__(channel, member, amount)
    
    @commands.has_any_role(TLE_ADMIN, TLE_MODERATOR, GIFT_ROLE)
    @bcs.command(brief='gift for collaborative contests')
    async def giftcc(self, ctx, *, cmd_txt):
        parsed = cmd_txt.split()
        if len(parsed) != 4:
            await ctx.send(f"Invalid command format. Use `bcs giftcc <@member1> <@member2> <@member3> <amount>`")
            return
        
        member1 = None
        member2 = None
        member3 = None
        
        try:
            user_id1 = (parsed[0][3:-1] if parsed[0][2] == '!' else parsed[0][2:-1]) if parsed[0][1] == '@' else parsed[0]
            user_id2 = (parsed[1][3:-1] if parsed[1][2] == '!' else parsed[1][2:-1]) if parsed[1][1] == '@' else parsed[1]
            user_id3 = (parsed[2][3:-1] if parsed[2][2] == '!' else parsed[2][2:-1]) if parsed[2][1] == '@' else parsed[2]
            
            user_id1 = int(user_id1) if user_id1.isdigit() else user_id1
            user_id2 = int(user_id2) if user_id2.isdigit() else user_id2
            user_id3 = int(user_id3) if user_id3.isdigit() else user_id3
            
            member1 = ctx.guild.get_member(user_id1)
            member2 = ctx.guild.get_member(user_id2)
            member3 = ctx.guild.get_member(user_id3)
            amount = int(parsed[3])
            
        except Exception as e:
            print(e)
            await ctx.send(f"Invalid command format. Use `bcs giftcc <@member1> <@member2> <@member3> <amount>`")
            return
        
        count = 0
        if member1 != None: count += 1
        if member2 != None: count += 1
        if member3 != None: count += 1

        amount1 = min(40, amount // count)
        amount2 = min(35, amount // count)
        amount3 = min(30, amount // count)
        
        if member1 != None: await self._gift(ctx.channel, member1, amount1)
        await asyncio.sleep(1)
        if member2 != None: await self._gift(ctx.channel, member2, amount2)
        await asyncio.sleep(1)
        if member3 != None: await self._gift(ctx.channel, member3, amount3)
    
    
    @commands.has_any_role(TLE_ADMIN, TLE_MODERATOR, GIFT_ROLE)
    @bcs.command(brief='gift for collaborative contests')
    async def giftssc(self, ctx, *, cmd_txt):
        parsed = cmd_txt.split()
        if len(parsed) != 3:
            await ctx.send(f"Invalid command format. Use `bcs giftssc <@member1> <@member2> <@member3>`")
            return
        
        member1 = None
        member2 = None
        member3 = None
        
        try:
            user_id1 = (parsed[0][3:-1] if parsed[0][2] == '!' else parsed[0][2:-1]) if parsed[0][1] == '@' else parsed[0]
            user_id2 = (parsed[1][3:-1] if parsed[1][2] == '!' else parsed[1][2:-1]) if parsed[1][1] == '@' else parsed[1]
            user_id3 = (parsed[2][3:-1] if parsed[2][2] == '!' else parsed[2][2:-1]) if parsed[2][1] == '@' else parsed[2]
            
            user_id1 = int(user_id1) if user_id1.isdigit() else user_id1
            user_id2 = int(user_id2) if user_id2.isdigit() else user_id2
            user_id3 = int(user_id3) if user_id3.isdigit() else user_id3
            
            member1 = ctx.guild.get_member(user_id1)
            member2 = ctx.guild.get_member(user_id2)
            member3 = ctx.guild.get_member(user_id3)
            
        except Exception as e:
            print(e)
            await ctx.send(f"Invalid command format. Use `bcs giftssc <@member1> <@member2> <@member3> <amount>`")
            return
        
        if member1 != None: await self._gift(ctx.channel, member1, 25)
        await asyncio.sleep(1)
        if member2 != None: await self._gift(ctx.channel, member2, 20)
        await asyncio.sleep(1)
        if member3 != None: await self._gift(ctx.channel, member3, 15)
    
    
    @bcs.command(brief="add vjudge ssc ranklist to league")
    async def update_ssc_result(self, ctx, contest_id: int, *, exclude: str = ''):
        result = await vjudge_scraper(contest_id)
        
        try:
            excluded = [x.strip() for x in exclude.split(',')]
        except:
            await ctx.send("Invalid excluded list. Use `;bcs update_ssc_result <contest_id> user_name1, user_name2, ...`")
            return
        
        result = [result[x] for x in result if result[x]['username'] not in excluded]
        for (i, user) in enumerate(result):
            user['rank'] = i + 1
                
        id = league_db.add_contest(contest_id, "VJudge")
        
        arank = 0
        for user in result:
            user_id = vjudge_db.get_id_from_vjudge_handle(user['username'])
            university = league_db.get_contestant_university(user_id)
            
            if user_id == None or university == None:
                continue
            
            arank += 1
            add = math.ceil(500.0 / (arank + 4))
            league_db.add_contest_result(user_id, id, user['rank'], add)

        title = f"UPDATED - SSC - {contest_id}"
        description = f"**Total valid participants:** {len(result)}\n"
        description += f"**Total excluded participants:** {len(excluded)}\n"
        description += f"**Updated for:** {arank} participants\n"
        
        await ctx.send(embed=discord.Embed(title=title, description=description, color=0x00ff00))
    
    
    @commands.group(brief='Vjudge commands', invoke_without_command=True)
    async def vjudge(self, ctx):
        await ctx.send_help(ctx.command)
        
        
    @vjudge.command(brief='identify vjudge handle')
    async def identify(self, ctx, handle: str):
        user = vjudge_db.get_vjudge_user(ctx.author.id)
        if user is not None:
            await ctx.send(f"**Your vjudge handle is already set to `{user[1]}`**\nContact Admin to change your handle")
            return
        
        other_user = vjudge_db.get_id_from_vjudge_handle(handle)
        if other_user is not None:
            await ctx.send(f"**The handle `{handle}` is already taken by {self.bot.get_user(other_user)}**")
            return
        
        vjudge_db.add_vjudge_user(ctx.author.id, handle)
        await ctx.send(f"**{ctx.author.mention} your vjudge handle has been set to `{handle}`**")
        
        
    @vjudge.command(brief='get vjudge handle')
    async def get_handle(self, ctx, member: discord.Member):
        user = vjudge_db.get_vjudge_handle_from_id(member.id)
        if user is None:
            await ctx.send(f"**Vjudge handle not set for {member.mention}**")
            return
        
        await ctx.send(f"**{member.mention}'s vjudge handle is `{user}`**")
        
        
    @vjudge.command(brief='get discord id from vjudge handle')
    async def get_id(self, ctx, handle: str):
        user_id = vjudge_db.get_id_from_vjudge_handle(handle)
        if user_id is None:
            await ctx.send(f"**Vjudge handle `{handle}` not found**")
            return
        
        user = await ctx.guild.fetch_member(user_id)
        await ctx.send(f"**`{handle}`'s discord id is {user.mention}**")
    
    
    @commands.has_any_role(TLE_ADMIN, TLE_MODERATOR)
    @vjudge.command(brief='set vjudge handle for user')
    async def set_handle(self, ctx, member: discord.Member, handle: str):
        user = vjudge_db.get_vjudge_user(member.id)
        
        other_user = vjudge_db.get_id_from_vjudge_handle(handle)
        if other_user is not None and other_user != member.id:
            await ctx.send(f"**The handle `{handle}` is already taken by {self.bot.get_user(other_user)}**")
            return
        
        if user is not None:
            vjudge_db.remove_vjudge_user(member.id)
        
        vjudge_db.add_vjudge_user(member.id, handle)
        await ctx.send(f"**{member.mention}'s vjudge handle has been set to `{handle}`**")
    
    
    @commands.has_any_role(TLE_ADMIN, TLE_MODERATOR)
    @vjudge.command(brief='remove vjudge handle for user')
    async def remove_handle(self, ctx, member: discord.Member):
        user = vjudge_db.get_vjudge_user(member.id)
        if user is None:
            await ctx.send(f"**Vjudge handle not set for {member.mention}**")
            return
        
        vjudge_db.remove_vjudge_user(member.id)
        await ctx.send(f"**{member.mention}'s vjudge handle has been removed**")
        
    
    async def _get_bytecoin_value(self):
        bytecoin_value_channel = self.bot.get_channel(BYTECOIN_VALUE_CHANNEL_ID)
        name = bytecoin_value_channel.name
        value = float(name.split(':')[1].split(' ')[1])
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
                mp[user['user_id']] = user['points']
        
        for user_id, points in mp.items():
            coins += points
            
        value = await self._get_bytecoin_value()
                
        await channel.edit(name=f"Total BDT: {value*coins:.2f}")
        
    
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
            for player in page['players']:
                if player['level'] >= 10: mp[int(player['id'])] = player['level']
        
        guild = self.bot.get_guild(GUILD_ID)
        if guild is None:
            return
        
        for member in guild.members:
            if member.bot or member.id not in mp:
                continue
            
            prev_level = xp_db.get_level(member.id)
            cur_level = mp[member.id]
            
            prev_role = await self._get_xp_role(prev_level)
            cur_role = await self._get_xp_role(cur_level)
            
            if prev_role == cur_role:
                continue
            
            print(cur_role)
            
            await member.remove_roles(*xp_role_map.values())
            await member.add_roles(cur_role)
            
            xp_db.add_user(member.id, cur_level)
            
            mod_channel = self.bot.get_channel(MOD_CHANNEL_ID)
            prize_channel = self.bot.get_channel(BCS_PRIZES_CHANNEL_ID)
            text = f"{member.mention} Congratulations on reaching Level {cur_level}. You now have the `{cur_role.name}` role."
            
            if cur_role.name == "BCS Preliminary": amount = 30
            if cur_role.name == "BCS Written": amount = 40
            if cur_role.name == "BCS Cadre": amount = 50
            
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
                mp[user['user_id']] = user['points']
            await asyncio.sleep(3)
        
        file_name = f"data/backup/backup_{datetime.datetime.now().strftime('%Y-%m-%d_%H-%M-%S')}.json"
        json.dump(mp, open(file_name, 'w'))
        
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

        for member in members:
            if member.bot:
                continue
            
            role = [role.id for role in member.roles if role.id in ALLOWED_ROLES]
            if len(role) != 1: continue
            
            league_db.add_contestant(member.id, role[0])
        
        print("DONE")
    
    @commands.group(brief='league commands', invoke_without_command=True)
    async def league(self, ctx):
        await ctx.send_help(ctx.command)
        
    @league.command(brief='start a new league')
    @commands.has_any_role(TLE_ADMIN, TLE_MODERATOR)
    async def new(self, ctx):
        await ctx.send("Are you sure you want to start a new league? (y/n)")
        try:
            msg = await self.bot.wait_for('message', timeout=30.0, check=lambda m: m.author == ctx.author and m.channel == ctx.channel)
        except asyncio.TimeoutError:
            await ctx.send("Timed out.")
            return
        
        if msg.content.lower() != 'y':
            await ctx.send("Aborted.")
            return
        
        league_db.start_new_league("BPL", league_db.get_season("BPL")+1)
        await ctx.send("New league started.")
        
        channel = self.bot.get_channel(LEAGUE_SEASON_CHANNEL_ID)
        await channel.edit(name=f"BPL Season: {league_db.get_season('BPL')}")
    
    
    @league.command(brief='Leaderboard for each season')
    async def leaderboard(self, ctx, season: int = None):
        if season is None:
            season = league_db.get_season("BPL")
            
        # generate the leaderboard
        results = league_db.get_season_results(season, "BPL")
        # contestant_id, SUM(point) tuples
        # sort by points
        results.sort(key=lambda x: x[1], reverse=True)
        
        # get the ranklist
        ranklist = []
        for (i, (contestant_id, points)) in enumerate(results):
            ranklist.append((contestant_id, points, i + 1))
            
        # get the role of each contestant
        rolelist = []
        memberlist = []
        guild = self.bot.get_guild(GUILD_ID)
        for (contestant_id, _, _) in ranklist:
            member = guild.get_member(contestant_id)
            role = league_db.get_contestant_university(contestant_id)
            role = guild.get_role(int(role)) if role is not None else None
            
            if member is None:
                memberlist.append("Unknown")
            else:
                memberlist.append(str(member))
            
            if role is None:
                rolelist.append("Unknown")
            else:
                rolelist.append(role.name if role is not None else "None")
        
        # generate the leaderboard
        leaderboard = []
        for i in range(len(ranklist)):
            leaderboard.append((f"{ranklist[i][2]}.", memberlist[i], rolelist[i], ranklist[i][1]))
        
        leaderboard = leaderboard[:10]
        # generate the leaderboard string
        leaderboard_str = "```\n"
        leaderboard_str += "Rank    Member               Role           Points\n"
        leaderboard_str += "---------------------------------------------------\n"
        for (rank, member, role, points) in leaderboard:
            leaderboard_str += f"{rank: <7}{member: <22}{role: <15}{points: <10}\n"
            
        leaderboard_str += "```"
        
        embed = discord.Embed(title=f"Leaderboard for Season {season}", description=leaderboard_str, color=0x00ff00)
        await ctx.send(embed=embed)    
        
    
    @league.command(brief='Show individual rank')
    async def rank(self, ctx, member: discord.Member=None):
        if member == None:
            member = ctx.author
        
        # print rank and points for the user        
        role = [role.id for role in member.roles if role.id in ALLOWED_ROLES]
        if len(role) != 1:
            await ctx.send("You are not a contestant.")
            return
        
        season = league_db.get_season("BPL")
        results = league_db.get_season_results(season, "BPL")
        
        rank = 0
        points = 0
        for (contestant_id, contestant_points) in results:
            rank += 1
            if contestant_id == member.id:
                points = contestant_points
                break
    
        title = f"**Member:** {member}\n"
        description += f"**Rank:** {rank}\n**Points:** {points}\n"
        embed = discord.Embed(title=title, description=description, color=0x00ff00)
        embed.set_footer(text=f"BPL Season {season}")
        
        await ctx.send(embed=discord.Embed(title=title, description=description, color=0x00ff00))
    
    
    async def cf_update(self, participated, rank, contest_id, contest_name):
        print("START CF UPDATE")
        # this id is the incremental id of the contest in the database
        id = league_db.add_contest(contest_id, "CodeForces")
        
        ranklist = []
        
        guild = self.bot.get_guild(GUILD_ID)
        for user_id in participated:
            member = guild.get_member(int(user_id))
            if member is None: continue
            if not any(role.id in ALLOWED_ROLES for role in member.roles): continue
            ranklist.append(user_id)
        
        for (i, user_id) in enumerate(ranklist):
            if any(x in contest_name.lower() for x in ["div. 3", "div. 4"]):
                points = 0
            else:
                points = int(math.ceil(2700.0 / (i + 9)))
                
            league_db.add_contest_result(user_id, id, rank[user_id], points)
        
        print("DONE CF UPDATE")
    
        
        
def setup(bot):
    bot.add_cog(BCS(bot))