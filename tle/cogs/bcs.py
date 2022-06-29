from os import environ

import asyncio
import discord
import selfcord
from discord.ext import commands, tasks

from tle.constants import TLE_ADMIN, TLE_MODERATOR

import tle.util.db

GIFT_ROLE = environ.get('GIFT_ROLE', 'Gifter')
MOD_CHANNEL_ID = int(environ.get('MOD_CHANNEL_ID'))
REP_BOT_ID = int(environ.get('REP_BOT_ID'))
SELFBOT_TOKEN = environ.get('SELFBOT_TOKEN')


vjudge_db = None


class BCS(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.selfbot = selfcord.Client()
        global vjudge_db
        vjudge_db = tle.util.db.VjudgeDbConn(tle.constants.VJUDGE_DB_FILE_PATH)
    
    @commands.Cog.listener()
    async def on_ready(self):
        asyncio.create_task(self.selfbot.start(SELFBOT_TOKEN))
        await self.selfbot.wait_until_ready()
        print(self.selfbot.user.name)        
    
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
    
    @commands.has_any_role(TLE_ADMIN, TLE_MODERATOR, GIFT_ROLE)
    @bcs.command(brief='setrep but with bot')
    async def gift(self, ctx, member: discord.Member, amount: int):
        """Gives a member a certain amount of rep"""
        
        if abs(amount) > 100:
            await ctx.send(f"amount must be an integer in range [-100, 100]")
            return
        
        channel = self.selfbot.get_channel(MOD_CHANNEL_ID)
        
        await channel.send(f"-rep {member.mention}")
        
        def check(message):
            if message.author.id != REP_BOT_ID: return False
            name = message.content.split("**")[1].strip()
            return message.channel.id == channel.id and name == member.name
        
        msg = await self.bot.wait_for('message', check=check)
        
        res = msg.content.split("**")
        name = res[1].strip()
        bytecoins = int(res[3].strip())
        try: rank = int(res[5].strip())
        except: rank = -1
        
        if -amount > bytecoins:
            await ctx.send(f"{member} has only {bytecoins} bytecoins")
            return
        
        # print(name, bytecoins, rank)
        
        await channel.send(f"-setrep {member.mention} {bytecoins + amount}")
        await ctx.send(f"**{member.mention} has been given {amount} bytecoins and now has {bytecoins + amount} bytecoins**")
    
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