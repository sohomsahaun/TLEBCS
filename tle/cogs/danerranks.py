from os import environ

import asyncio
import discord
import selfcord
from discord.ext import commands, tasks

from tle.constants import TLE_ADMIN, TLE_MODERATOR

GUILD_ID = int(environ.get('GUILD_ID'))
REP_BOT_ID = int(environ.get('REP_BOT_ID'))
MOD_CHANNEL_ID = int(environ.get('MOD_CHANNEL_ID'))
TOKEN1 = environ.get('TOKEN1')
TOKEN2 = environ.get('TOKEN2')
TOKEN3 = environ.get('TOKEN3')
TOKEN4 = environ.get('TOKEN4')
TOKEN5 = environ.get('TOKEN5')


role_map = {}
last_role = {}
vjudge_db = None

class DanerRank(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.selbots = [selfcord.Client(), selfcord.Client(), selfcord.Client(), selfcord.Client(), selfcord.Client()]
        self.selfbot_tokens = [TOKEN1, TOKEN2, TOKEN3, TOKEN4, TOKEN5]
        print(self.selfbot_tokens)
    
    @commands.Cog.listener()
    async def on_ready(self):
        for i in range(5):
            # asyncio.create_task(self.selbots[i].start(self.selfbot_tokens[i]))
            try: 
                await self.selbots[i].login(self.selfbot_tokens[i])
                await selfbots[i].wait_until_ready()
                
            except Exception as e:
                print(e)
                continue
            
            except Exception as
            print('Logged in as')
            print(self.selbots[i].user.name)
            print(self.selbots[i].user.id)
            print('------')
            
        # self.update_nicks.start()
            
    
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
        
        for selfbot in self.selbots:
            await selfbot.wait_until_ready()
            
        print("Starting update_nicks")
        
        channel = self.bot.selfbot.get_channel(MOD_CHANNEL_ID)
        await channel.send('-toprep')
        
        def check(m):
            return m.author.id == REP_BOT_ID and m.channel.id == MOD_CHANNEL_ID
        
        msg = await self.bot.wait_for('message', check=check)
        
        rank_text = msg.embeds[0].description
        
        ranklist = rank_text.splitlines()
        ranklist = ranklist[2:]
        
        top_users = []
        for i in range(5):
            member_name = ranklist[i].split('-')[1].strip()
            member = channel.guild.get_member_named(member_name)
            top_users.append(member)
            
        for (i, member) in enumerate(top_users):
            try: await member.edit(nick=f'[{i+1}] {member}')
            except Exception as e: print(e)
        
        print("Finished update_nicks")
        
        
        
def setup(bot):
    bot.add_cog(DanerRank(bot))