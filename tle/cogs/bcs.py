from os import environ

import requests
import asyncio
import discord
import selfcord
from discord.ext import commands, tasks

from tle.util import codeforces_common as cf_common
from tle.constants import TLE_ADMIN, TLE_MODERATOR, ALLOWED_ROLES

import tle.util.db

GUILD_ID = int(environ.get('GUILD_ID'))
GIFT_ROLE = environ.get('GIFT_ROLE', 'Gifter')
REP_BOT_ID = int(environ.get('REP_BOT_ID'))
SELFBOT_TOKEN = environ.get('SELFBOT_TOKEN')
MOD_CHANNEL_ID = int(environ.get('MOD_CHANNEL_ID'))
BYTECOIN_CHANNEL_ID = int(environ.get('BYTECOIN_CHANNEL_ID'))
BCS_PRIZES_CHANNEL_ID = int(environ.get('BCS_PRIZES_CHANNEL_ID'))

role_map = {}
last_role = {}
vjudge_db = None

class BCS(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.selfbot = selfcord.Client()
        self.bot.selfbot = self.selfbot
        global vjudge_db
        vjudge_db = tle.util.db.VjudgeDbConn(tle.constants.VJUDGE_DB_FILE_PATH)
    
    
    async def _init_roles(self):
        guild = self.bot.get_guild(GUILD_ID)
        roles = await guild.fetch_roles()
        
        # - Elon Musk (if you have >= 2000 bytecoins)
        # - Jeff Bezos (>= 1000 bytecoins)
        # - Bill Gates (>= 500 bytecoins)
        # - Mark Zuckerberg (>= 250 bytecoins)
        # - Warren Buffett (>= 100 bytecoins)        
        for role in roles:
            if role.name.startswith('Warren Buffet'): role_map[100] = role
            if role.name.startswith('Mark Zuckerberg'): role_map[250] = role
            if role.name.startswith('Bill Gates'): role_map[500] = role
            if role.name.startswith('Jeff Bezos'): role_map[1000] = role
            if role.name.startswith('Elon Musk'): role_map[2000] = role
        
        for key in sorted(role_map.keys()):
            print(f"{key}: {role_map[key]}")
         
            
    async def _get_role(self, bytecoins: int):
        role = None
        for key in role_map:
            if bytecoins >= key:
                role = role_map[key]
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
                if role in role_map.values():
                    now_role = role
                    break
            if now_role is not None:
                last_role[member.id] = now_role
    
    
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
        if message.author.id != 204255221017214977: return
        if not message.content.startswith("**"): return
        
        res = message.content.split("**")
        
        guild = self.bot.get_guild(GUILD_ID)
        member = discord.utils.get(guild.members, name=res[1].strip())
        
        bytecoins = int(res[3].strip())
        role = await self._get_role(bytecoins)
        
        await member.remove_roles(*role_map.values())
        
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
    
    
    # self, ctx, contest_id, and the rest are contest_name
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
        
        class EmptyContext:
            pass
        ctx2 = EmptyContext()
        ctx2.channel = self.bot.get_channel(MOD_CHANNEL_ID)
        ctx2.guild = ctx2.channel.guild
        
        winners = 5 if (all(x in contest_name.lower() for x in ['div. 1', 'div. 2']) or "global" in contest_name.lower()) else 3
        print(winners)
        title = f"Top {winners} - {contest_name} - {contest_id}"
        
        add_bytecoins = [35,30,25,20,15] if winners == 5 else [30,25,20]
        description = f"**Congratulations** to the winners of {contest_name}. Here is a small gift from BCS:"
        description += "\n\n"
        
        count = 0
        for i in range(len(participated)):
            if count >= winners: break
            
            member = ctx2.guild.get_member(participated[i])
            if not any(role.id in ALLOWED_ROLES for role in member.roles): continue
            
            now = f"{count+1}. {id_to_handle[participated[i]]} ({rank[participated[i]]}) - {member.mention}"
            now += f" => **+{add_bytecoins[count]} bytecoins**\n"
            cmd = self.bot.get_command('bcs gift')
            await cmd.__call__(ctx2, member, add_bytecoins[count])
            await asyncio.sleep(2)
            description += now
            count += 1
        
        embed = discord.Embed(title=title, description=description, color=0x00ff00)
        channel = self.bot.get_channel(BCS_PRIZES_CHANNEL_ID)
        
        await channel.send(embed=embed)
    
    
    @bcs.command(brief="Test contest update")
    async def contest_update2(self, ctx, contest_id, *, contest_name):
        class EmptyContext:
            pass
        ctx2 = EmptyContext()
        ctx2.channel = ctx.channel
        ctx2.guild = ctx.channel.guild
        
        cmd = self.bot.get_command('bcs contest_update')
        await cmd.__call__(ctx2, contest_id, contest_name=contest_name)
    
    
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
        
        ctx2 = ctx.channel
        cmd = self.bot.get_command('bcs gift')
        
        count = 0
        if member1 != None: count += 1
        if member2 != None: count += 1
        if member3 != None: count += 1
        
        amount = min(30, amount // count)
        
        if member1 != None: await cmd.__call__(ctx2, member1, amount)
        await asyncio.sleep(1)
        if member2 != None: await cmd.__call__(ctx2, member2, amount)
        await asyncio.sleep(1)
        if member3 != None: await cmd.__call__(ctx2, member3, amount)
    
    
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
        
    
def setup(bot):
    bot.add_cog(BCS(bot))