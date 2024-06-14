import importlib
import asyncio
from typing import List, Tuple, Optional
import requests
from fastapi import FastAPI

# Import the bcs_db_conn module from the tle/util/db/ directory
spec = importlib.util.spec_from_file_location("bcs_db_conn", "tle/util/db/bcs_db_conn.py")
bcs_db_conn = importlib.util.module_from_spec(spec)
spec.loader.exec_module(bcs_db_conn)

app = FastAPI()

# Placeholder for relevant variables
league_db = bcs_db_conn.LeagueDBConn()
# Placeholder for database functions

@app.get('/hello')
async def hello():
    return {"message": "Hello World"}

from typing import Optional

# season info
@app.get('/league', summary="Get league info by season")
async def league(season: int, league_type: str):
    league = await league_db.get_league(season, league_type)
    if league is None:
        return {"details": "doesn't exist"}
    return league

# user league data
@app.get('/user_league_data')
async def user_league_data(user_id: int, season: int, league_type: str):
    user_data = await league_db.get_contestant_results(user_id, season, league_type)
    if not user_data:
        return {"details": "no data"}
    return user_data

@app.get('/university', summary="Get university wise data")
async def university():
    contestants = await league_db.get_contestants()

    university_data = {}
    for contestant_id, contestant_data in contestants.items():
        university = contestant_data.get('university', None)
        if university is None:
            university = 'Unlisted'
        if university not in university_data:
            university_data[university] = {'count': 0, 'contestants': []}
        university_data[university]['count'] += 1
        university_data[university]['contestants'].append(contestant_data.get('name', contestant_id))

    return university_data

@app.get('/leaderboard')
async def leaderboard(season: int, skip: int = 0, limit: Optional[int] = 20):
    results = await league_db.get_season_results(season, "BPL")
    contestants = await league_db.get_contestants()

    paginated_results = results[skip:skip + limit]

    jsonData = []
    for i, (contestant_id, contestant_points) in enumerate(paginated_results, start=skip + 1):
        if contestant_id not in contestants:
            continue
        name = contestants[contestant_id].get('name', None)
        cf_handle = contestants[contestant_id].get('cf_handle', None)
        vjudge_handle = contestants[contestant_id].get('vjudge_handle', None)
        university = contestants[contestant_id].get('university', None)

        member_entry = {
            "name": name,
            "rank": i,
            "points": contestant_points,
            "cf_handle": cf_handle,
            "vjudge_handle": vjudge_handle,
            "university": university
        }

        jsonData.append(member_entry)

    return {"details": "leaderboard for a season", "season": season, "data": jsonData}

# @app.get('/bytecoins/leaderboard', tags=['bytecoins'])
# async def bytecoins_leaderboard():
#     mp = dict()
#     for i in range(5):
#         url = f"https://yagpdb.xyz/api/{GUILD_ID}/reputation/leaderboard?limit=100&offset={i * 100}"
#         top_users = requests.get(url).json()
#         for user in top_users:
#             mp[user['user_id']] = user['points']
#         await asyncio.sleep(3)

#     guild = None  # Replace with actual guild instance
#     jsonData = []
#     for (i, (user_id, points)) in enumerate(mp.items()):
#         member = guild.get_member(user_id) if guild else None  # Replace with actual member retrieval
#         member_entry = {
#             "rank": i + 1,
#             "name": str(member),
#             "points": points
#         }

#         jsonData.append(member_entry)

#     return jsonData

@app.get('/user')
async def get_user_metadata(user_id: int):
    contestant_data = await league_db.get_contestant(user_id)
    if not contestant_data:
        return {"details": "doesn't exist"}
    name = contestant_data.get('name', None)
    cf_handle = contestant_data.get('cf_handle', None)
    vjudge_handle = contestant_data.get('vjudge_handle', None)
    university = contestant_data.get('university', None)

    contestant_results = await league_db.get_contestant_results(user_id)
    print(contestant_results)
    points = sum(result['point'] for result in contestant_results)
    return {
        "name": name,
        "cf_handle": cf_handle,
        "vjudge_handle": vjudge_handle,
        "current_league_points": points,
        "university": university
    }

# Start the FastAPI server
if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)