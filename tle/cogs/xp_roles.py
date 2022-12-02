from os import environ

import asyncio
import discord
import requests
from discord.ext import commands, tasks

from tle.constants import TLE_ADMIN, TLE_MODERATOR

GUILD_ID = int(environ.get('GUILD_ID'))
REP_BOT_ID = int(environ.get('REP_BOT_ID'))
MOD_CHANNEL_ID = int(environ.get('MOD_CHANNEL_ID'))
XP_CHANNEL_1 = environ.get('XP_CHANNEL_1')
XP_CHANNEL_2 = environ.get('XP_CHANNEL_2')
XP_CHANNEL_3 = environ.get('XP_CHANNEL_3')
XP_CHANNEL_4 = environ.get('XP_CHANNEL_4')
XP_CHANNEL_5 = environ.get('XP_CHANNEL_5')

role_map = {}
last_role = {}
vjudge_db = None

class DanerRank(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.xp_channel_ids = [XP_CHANNEL_1, XP_CHANNEL_2, XP_CHANNEL_3, XP_CHANNEL_4, XP_CHANNEL_5]
    
    @commands.Cog.listener()
    async def on_ready(self):
        self.update_nicks.start()
            
    
    @tasks.loop(minutes=5)
    async def update_nicks(self):
        # ````
        # -- Points -- User
        # 01:    723 - Aritra#3834
        # 02:    698 - YouKn0wWho#0762
        # 03:    540 - dimdum#7118
        # 04:    489 - Sachin Deb#5146
        # 05:    452 - As-Sami#9096
        # continues like this
        # ranklist in this format
        
        # get the ranklist
            
        print("Starting update_nicks")

        url = f"https://yagpdb.xyz/api/{GUILD_ID}/reputation/leaderboard?limit={len(self.xp_channel_ids)}"
        top_users = requests.get(url).json()
        
        for i in range(len(self.xp_channel_ids)):
            name = f"{i+1}: {top_users[i]['username']} - {top_users[i]['points']}"
            channel = self.bot.get_channel(int(self.xp_channel_ids[i]))
            await channel.edit(name=name)
        
        print("Finished update_nicks")
        
        
        
def setup(bot):
    bot.add_cog(DanerRank(bot))