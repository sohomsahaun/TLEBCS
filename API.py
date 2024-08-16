import importlib
import asyncio
from typing import List, Tuple, Optional
import requests
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
import uvicorn
import time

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
league_db.dbfor = "API"
cf_db = bcs_db_conn.CFDBConn()
cheaters_db = bcs_db_conn.CheatersDBConn()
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
    for i, (contestant_id, _, _) in enumerate(results):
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
    results = (await league_db.get_season_results(season, "BPL")).copy()
    contestants = await league_db.get_contestants()

    ranked_contestants = [contestant_id for contestant_id, _, _ in results]
    for contestant_id in contestants.keys():
        if contestant_id not in ranked_contestants:
            results.append((contestant_id, 0, len(ranked_contestants) + 1))

    paginated_results = results[(page - 1) * size : page * size]

    jsonData = []
    for i, (contestant_id, contestant_points, rank) in enumerate(paginated_results):
        name = contestants[contestant_id].get("name", "Unknown")
        cf_handle = contestants[contestant_id].get("cf_handle", None)
        vjudge_handle = contestants[contestant_id].get("vjudge_handle", None)
        university = contestants[contestant_id].get("university", None)
        cf_rating = contestants[contestant_id].get("cf_rating", None)

        member_entry = {
            "name": name,
            "user_id": str(contestant_id),
            "rank": rank,
            "points": contestant_points,
            "cf_handle": cf_handle,
            "vjudge_handle": vjudge_handle,
            "university": university,
            "cf_rating": cf_rating,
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
    cf_rating = contestant_data.get("cf_rating", None)

    return {
        "name": name,
        "cf_handle": cf_handle,
        "vjudge_handle": vjudge_handle,
        "university": university,
        "cf_rating": cf_rating,
    }


@app.get("/cf_contests", summary="Get list of recent finished contests")
async def get_cf_contests():
    try:
        response = requests.get("https://codeforces.com/api/contest.list?gym=false")
        data = response.json()
        if data["status"] != "OK":
            return []

        contests = data["result"]
        # return contests having id >= 1975
        contests = [
            contest
            for contest in contests
            if contest["id"] >= 1975 and contest["phase"] == "FINISHED"
        ]
        # sort contests by id in descending order
        contests.sort(key=lambda x: x["id"], reverse=True)
        return contests
    except Exception as e:
        print("Error fetching cf contests", e)
        # return at least one contest to show in the UI when CF API is down
        return [
            {
                "id": 1978,
                "name": "Codeforces Round 953 (Div. 2)",
                "type": "CF",
                "phase": "FINISHED",
                "frozen": False,
                "durationSeconds": 7200,
                "startTimeSeconds": 1718528700,
                "relativeTimeSeconds": 650029,
            },
        ]


@app.get("/cf_contest_standings", summary="Get BD standings for a contest")
async def get_cf_contest_standings(
    contestId: int, forceRefresh: Optional[bool] = False
):
    if contestId < 1975:
        return {"details": "Need contest id >= 1975"}
    try:
        if not forceRefresh:
            # Check if standings are already in the DB
            standings = await cf_db.get_contest_standings(contestId)
            if standings:
                return standings

        # Fetch standings from Codeforces API
        response = requests.get(
            f"https://codeforces.com/api/contest.standings?contestId={contestId}&from=1&showUnofficial=false"
        )
        data = response.json()
        if data["status"] != "OK":
            return []

        rows = data["result"]["rows"]
        handles = [row["party"]["members"][0]["handle"] for row in rows]

        print("Fetched standings for", len(handles), "users", "in contest", contestId)

        # Fetch user info using user.ratedList API
        response = requests.get(
            f"https://codeforces.com/api/user.ratedList?activeOnly=false&includeRetired=true&contestId={contestId}"
        )
        user_data = response.json()
        user_info = {}
        if user_data["status"] == "OK":
            for user in user_data["result"]:
                user_info[user["handle"]] = user

        print("Fetched user info for", len(user_info), "users")

        # Filter Bangladeshi contestants and prepare standings
        bd_standings = []
        for row in rows:
            handle = row["party"]["members"][0]["handle"]
            if handle in user_info and user_info[handle].get("country") == "Bangladesh":
                bd_standings.append(
                    {
                        "rank": row["rank"],
                        "handle": handle,
                        "points": row["points"],
                        "penalty": row["penalty"],
                        "successfulHackCount": row["successfulHackCount"],
                        "unsuccessfulHackCount": row["unsuccessfulHackCount"],
                        "problemResults": row["problemResults"],
                        "user_info": user_info[handle],
                    }
                )

        # sort standings by rank
        bd_standings.sort(key=lambda x: x["rank"])
        print("Fetched standings for", len(bd_standings), "Bangladeshi users")

        official_contestant_count = len(bd_standings)

        # take top 100 users
        bd_standings = bd_standings[:100]
        # there is a limit of 1 MB to a document in firebase
        # per user we use using around 0.6 KB of data, so 100 users will be fine
        # print(bd_standings)

        # Store standings in DB
        print("Saving standings in DB for the top 100 users")
        data_to_upload = {
            "official_contestant_count": official_contestant_count,
            "contest": data["result"]["contest"],
            "problems": data["result"]["problems"],
            "standings": bd_standings,
        }
        await cf_db.save_contest_standings(contestId, data_to_upload)

        return data_to_upload
    except Exception as e:
        print("Error fetching cf contest standings", e)
        return []


@app.get("/cheaters")
async def get_cheaters():
    cheaters = await cheaters_db.get_all_cheaters()
    total_cheaters = len(cheaters)
    # filter the ones who don't have has_apologized field
    cheaters = [cheater for cheater in cheaters if not cheater.get("has_apologized")]
    return {"total_cheaters": total_cheaters, "listed_cheaters": cheaters}


@app.post("/add_cheater")
async def add_cheater(
    password: str,
    name: str,
    university: str,
    cf_id: str,
    contest_title: str,
    contest_link: str,
    reason: str,
):
    if password != "bruh71":
        return {"details": "invalid password"}
    await cheaters_db.add_cheater(
        name, university, cf_id, contest_title, contest_link, reason
    )
    return {"details": "added"}


@app.post("/apologize")
async def apologize(password: str, cf_id: str):
    if password != "bruh71":
        return {"details": "invalid password"}
    history = await cheaters_db.get_cheating_history(cf_id)
    if not history or len(history) == 0:
        return {"details": "no history found"}
    if len(history) > 1:
        return {"details": "the user has already apologized once and cheated again"}
    if history[0].get("has_apologized"):
        return {"details": "already apologized"}
    await cheaters_db.apologize(cf_id)
    return {"details": "apologized"}


# Start the FastAPI server
if __name__ == "__main__":
    # locally, it will reload the server on file changes
    uvicorn.run(app, host="0.0.0.0", port=8000)
