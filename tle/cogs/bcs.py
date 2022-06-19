from os import environ

import asyncio
import discord
import selfcord
from discord.ext import commands, tasks
from tle.constants import TLE_ADMIN, TLE_MODERATOR

GIFT_ROLE = environ.get('GIFT_ROLE', 'Gifter')
MOD_CHANNEL_ID = int(environ.get('MOD_CHANNEL_ID'))
REP_BOT_ID = int(environ.get('REP_BOT_ID'))
SELFBOT_TOKEN = environ.get('SELFBOT_TOKEN')

class BCS(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.selfbot = selfcord.Client()
    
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
    
    @commands.has_any_role(TLE_ADMIN, TLE_MODERATOR, GIFT_ROLE)
    @bcs.command(brief='setrep but with bot')
    async def gift(self, ctx, member: discord.Member, amount: int):
        """Gives a member a certain amount of rep"""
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
        
        # print(name, bytecoins, rank)
        
        await channel.send(f"-setrep {member.mention} {bytecoins + amount}")
        await ctx.send(f"**{member.mention} has been given {amount} bytecoins and now has {bytecoins + amount} bytecoins**")
     
def setup(bot):
    bot.add_cog(BCS(bot))