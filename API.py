import importlib
import asyncio
from typing import List, Tuple, Optional
import requests
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
import uvicorn

# Import the bcs_db_conn module from the tle/util/db/ directory
spec = importlib.util.spec_from_file_location(
    "bcs_db_conn", "tle/util/db/bcs_db_conn.py"
)
bcs_db_conn = importlib.util.module_from_spec(spec)
spec.loader.exec_module(bcs_db_conn)

app = FastAPI()

# Add CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000", "https://therealbcs.com"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Placeholder for relevant variables
league_db = bcs_db_conn.LeagueDBConn()
# Placeholder for database functions


@app.get("/hello")
async def hello():
    return {"message": "Hello World"}


# season info
@app.get("/league", summary="Get league info by season")
async def league(season: int, league_type: str):
    league = await league_db.get_league(season, league_type)
    if league is None:
        return {"details": "doesn't exist"}
    return league


# user league data
@app.get("/user_league_data")
async def user_league_data(user_id: int, season: int, league_type: str):
    user_data = await league_db.get_contestant_results(user_id, season, league_type)
    if not user_data:
        return {"details": "no data"}
    contests = await league_db.get_contests()
    # attach contest info to user data
    for row in user_data:
        contest_id = row["contest_id"]
        print(contest_id)
        # convert contestent_id to string for json serialization not causing overflow issues
        row["contestant_id"] = str(row["contestant_id"])
        contest_data = contests.get(contest_id, None)
        if contest_data:
            row["contest_real_id"] = contest_data.get("contest_real_id", None)
            row["contest_type"] = contest_data.get("type", None)
            row["contest_timestamp"] = contest_data.get("timestamp", None)
            row["contest_name"] = contest_data.get("name", None)
            row["contest_url"] = contest_data.get("url", None)

    return user_data


@app.get("/user_league_rank")
async def user_league_rank(user_id: int, season: int, league_type: str):
    results = await league_db.get_season_results(season, league_type)
    rank = None
    for i, (contestant_id, _) in enumerate(results):
        if contestant_id == user_id:
            rank = i + 1
            break

    return rank


@app.get("/university", summary="Get university wise data")
async def university():
    contestants = await league_db.get_contestants()

    university_data = {}
    for contestant_id, contestant_data in contestants.items():
        university = contestant_data.get("university", None)
        if university is None:
            university = "Unlisted"
        if university not in university_data:
            university_data[university] = 0
        university_data[university] += 1

    return university_data


@app.get("/leaderboard")
async def leaderboard(season: int, page: int = 1, size: Optional[int] = 20):
    results = await league_db.get_season_results(season, "BPL")
    contestants = await league_db.get_contestants()

    paginated_results = results[(page - 1) * size : page * size]
    print(paginated_results)

    jsonData = []
    for i, (contestant_id, contestant_points) in enumerate(paginated_results):
        if contestant_id not in contestants:
            name = "Unknown"
            cf_handle = None
            vjudge_handle = None
            university = None
        else:
            name = contestants[contestant_id].get("name", None)
            cf_handle = contestants[contestant_id].get("cf_handle", None)
            vjudge_handle = contestants[contestant_id].get("vjudge_handle", None)
            university = contestants[contestant_id].get("university", None)

        member_entry = {
            "name": name,
            "user_id": str(contestant_id),
            "rank": (page - 1) * size + i + 1,
            "points": contestant_points,
            "cf_handle": cf_handle,
            "vjudge_handle": vjudge_handle,
            "university": university,
        }

        jsonData.append(member_entry)

    return {"season": season, "total_participants": len(results), "data": jsonData}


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


@app.get("/user")
async def get_user_metadata(user_id: int):
    contestant_data = await league_db.get_contestant(user_id)
    if not contestant_data:
        return {"details": "doesn't exist"}
    name = contestant_data.get("name", None)
    cf_handle = contestant_data.get("cf_handle", None)
    vjudge_handle = contestant_data.get("vjudge_handle", None)
    university = contestant_data.get("university", None)

    return {
        "name": name,
        "cf_handle": cf_handle,
        "vjudge_handle": vjudge_handle,
        "university": university,
    }


# Start the FastAPI server
if __name__ == "__main__":
    # locally, it will reload the server on file changes
    uvicorn.run(app, host="0.0.0.0", port=8000)
