import time
import random
import asyncio
from google.cloud import firestore
from google.oauth2 import service_account
from functools import wraps
from google.api_core import exceptions as gcp_exceptions

# Initialize Firestore client globally
cred = service_account.Credentials.from_service_account_file("therealbcs-firebase.json")
client = firestore.AsyncClient(credentials=cred)

# Cache connection status to avoid repeated checks
_connection_status_cache = {"status": None, "last_check": 0, "cache_duration": 30}
_connection_check_lock = asyncio.Lock()


async def check_firestore_connection():
    """Check Firestore connection with caching and rate limit handling."""
    async with _connection_check_lock:
        current_time = time.time()
        # Use cached status if it's recent (within cache_duration seconds)
        if (_connection_status_cache["status"] is not None and 
            current_time - _connection_status_cache["last_check"] < _connection_status_cache["cache_duration"]):
            return _connection_status_cache["status"]
        
        try:
            # Only do a read operation (no write) to avoid quota issues
            # Try to read from a collection that should exist
            doc_ref = client.collection("league_contestants").limit(1)
            await asyncio.wait_for(doc_ref.get(), timeout=2)
            _connection_status_cache["status"] = True
            _connection_status_cache["last_check"] = current_time
            return True
        except asyncio.TimeoutError:
            print("Firestore connection check timed out.")
            _connection_status_cache["status"] = False
            _connection_status_cache["last_check"] = current_time
            return False
        except gcp_exceptions.ResourceExhausted as e:
            # Handle 429 Quota exceeded errors specifically
            error_str = str(e)
            if "429" in error_str or "quota" in error_str.lower() or "Quota exceeded" in error_str:
                print(f"Firestore quota exceeded. Waiting before retry...")
                _connection_status_cache["status"] = False
                _connection_status_cache["last_check"] = current_time
                return False
            raise
        except Exception as e:
            error_str = str(e)
            if "429" in error_str or "quota" in error_str.lower() or "Quota exceeded" in error_str:
                print(f"Firestore quota exceeded: {e}")
                _connection_status_cache["status"] = False
                _connection_status_cache["last_check"] = current_time
                return False
            print(f"Error checking Firestore connection: {e}")
            _connection_status_cache["status"] = False
            _connection_status_cache["last_check"] = current_time
            return False


async def wait_for_firestore_connection():
    """Wait for Firestore connection with exponential backoff for quota errors."""
    max_retries = 10
    base_delay = 1.0
    max_delay = 60.0
    retry_count = 0
    
    while not await check_firestore_connection():
        if retry_count >= max_retries:
            print(f"Firestore connection failed after {max_retries} retries. Continuing anyway...")
            break
        
        # Exponential backoff: 1s, 2s, 4s, 8s, 16s, 32s, 60s (capped)
        delay = min(base_delay * (2 ** retry_count), max_delay)
        print(f"Waiting for Firestore connection... (retry {retry_count + 1}/{max_retries}, waiting {delay:.1f}s)")
        await asyncio.sleep(delay)
        retry_count += 1


# Wrapper function to ensure Firestore connection and handle rate limits
def ensure_firestore_connection(func):
    @wraps(func)
    async def wrapper(*args, **kwargs):
        await wait_for_firestore_connection()
        
        # Retry logic for quota/rate limit errors
        max_retries = 3
        base_delay = 2.0
        
        for attempt in range(max_retries):
            try:
                return await func(*args, **kwargs)
            except gcp_exceptions.ResourceExhausted as e:
                error_str = str(e)
                if ("429" in error_str or "quota" in error_str.lower() or 
                    "Quota exceeded" in error_str or "RESOURCE_EXHAUSTED" in error_str):
                    if attempt < max_retries - 1:
                        # Exponential backoff: 2s, 4s, 8s
                        delay = base_delay * (2 ** attempt)
                        print(f"Firestore quota exceeded in {func.__name__}, retrying after {delay:.1f}s (attempt {attempt + 1}/{max_retries})")
                        await asyncio.sleep(delay)
                        # Invalidate connection cache to force recheck
                        _connection_status_cache["status"] = None
                        continue
                    else:
                        print(f"Firestore quota exceeded in {func.__name__} after {max_retries} attempts")
                        raise
                else:
                    raise
            except Exception as e:
                error_str = str(e)
                # Check for 429 in any exception message
                if "429" in error_str or "quota" in error_str.lower() or "Quota exceeded" in error_str:
                    if attempt < max_retries - 1:
                        delay = base_delay * (2 ** attempt)
                        print(f"Firestore quota error in {func.__name__}, retrying after {delay:.1f}s (attempt {attempt + 1}/{max_retries})")
                        await asyncio.sleep(delay)
                        _connection_status_cache["status"] = None
                        continue
                    else:
                        print(f"Firestore quota error in {func.__name__} after {max_retries} attempts")
                        raise
                else:
                    raise
        
        # Should not reach here, but just in case
        return await func(*args, **kwargs)

    return wrapper


class LeagueDBConn:
    def __init__(self):
        self.leaderboard_cache = {}
        self.contestant_cache = None
        self.contest_cache = None

    async def set_cache_false(self, key: str):
        bot_cache_ref = client.collection("bot_cache")
        api_cache_ref = client.collection("api_cache")

        cache_doc = await bot_cache_ref.document(key).get()
        if cache_doc.exists:
            await bot_cache_ref.document(key).update({"cached": False})

        cache_doc = await api_cache_ref.document(key).get()
        if cache_doc.exists:
            await api_cache_ref.document(key).update({"cached": False})

    @ensure_firestore_connection
    async def add_contestant(
        self, contestant_id, name, cf_handle, vjudge_handle, university, cf_rating
    ):
        doc_ref = client.collection("league_contestants").document(str(contestant_id))
        await doc_ref.set(
            {
                "name": name,
                "cf_handle": cf_handle,
                "vjudge_handle": vjudge_handle,
                "university": university,
                "cf_rating": cf_rating,
            }
        )
        self.contestant_cache = None
        await self.set_cache_false("contestants")

    @ensure_firestore_connection
    async def add_contestants(self, contestants):
        batch = client.batch()
        # contestants -> name, cf_handle, vjudge_handle, university
        for (
            contestant_id,
            name,
            cf_handle,
            vjudge_handle,
            university,
            cf_rating,
        ) in contestants:
            doc_ref = client.collection("league_contestants").document(
                str(contestant_id)
            )
            batch.set(
                doc_ref,
                {
                    "name": name,
                    "cf_handle": cf_handle,
                    "vjudge_handle": vjudge_handle,
                    "university": university,
                    "cf_rating": cf_rating,
                },
            )
        await batch.commit()
        self.contestant_cache = None
        await self.set_cache_false("contestants")

    @ensure_firestore_connection
    async def get_contestant(self, contestant_id):
        if self.dbfor == "BOT":
            cache_ref = client.collection("bot_cache")
        else:
            cache_ref = client.collection("api_cache")
        cache_doc = await cache_ref.document("contestants").get()
        if (
            cache_doc.exists
            and cache_doc.to_dict().get("cached", False)
            and self.contestant_cache
        ):
            print("Using cache for contestant")
            print(cache_doc.to_dict())
            if contestant_id not in self.contestant_cache:
                return None
            return self.contestant_cache[contestant_id]

        doc_ref = client.collection("league_contestants").document(str(contestant_id))
        doc = await doc_ref.get()

        return doc.to_dict() if doc.exists else None

    @ensure_firestore_connection
    async def get_contestants(self):
        if self.dbfor == "BOT":
            cache_ref = client.collection("bot_cache")
        else:
            cache_ref = client.collection("api_cache")
        cache_doc = await cache_ref.document("contestants").get()

        if (
            cache_doc.exists
            and cache_doc.to_dict().get("cached", False)
            and self.contestant_cache
        ):
            print("Using cache for contestants")
            return self.contestant_cache
        contestants_ref = client.collection("league_contestants")
        contestants = await contestants_ref.get()
        self.contestant_cache = {
            int(contestant.id): contestant.to_dict() for contestant in contestants
        }
        if cache_doc.exists:
            await cache_ref.document("contestants").update({"cached": True})
        else:
            await cache_ref.document("contestants").set({"cached": True})
        return self.contestant_cache

    @ensure_firestore_connection
    async def start_new_league(self, league_type, season):
        leagues_ref = client.collection("leagues")
        query = (
            leagues_ref.where("type", "==", league_type)
            .order_by("season", direction=firestore.Query.DESCENDING)
            .limit(1)
        )
        last_league = await query.get()

        if last_league:
            last_league_id = last_league[0].id
            # Check if the last league already has an end time, if so, don't update
            last_league = last_league[0].to_dict()
            if last_league.get("season_end_time", None) == None:
                await leagues_ref.document(last_league_id).update(
                    {"season_end_time": int(time.time())}
                )

        season_start_time = int(time.time())
        await leagues_ref.add(
            {
                "type": league_type,
                "season": season,
                "season_start_time": season_start_time,
                "season_end_time": None,
            }
        )

    @ensure_firestore_connection
    async def get_current_season(self, league_type):
        leagues_ref = client.collection("leagues")
        query = (
            leagues_ref.where("type", "==", league_type)
            .order_by("season", direction=firestore.Query.DESCENDING)
            .limit(1)
        )
        league = await query.get()
        if not league:
            return None
        league = league[0].to_dict()
        if league["season_end_time"] == None:
            league["season_end_time"] = int(time.time())
        return league

    @ensure_firestore_connection
    async def get_league(self, season, league_type):
        leagues_ref = client.collection("leagues")
        query = (
            leagues_ref.where("season", "==", season)
            .where("type", "==", league_type)
            .limit(1)
        )
        league = await query.get()
        return league[0].to_dict() if league else None

    @ensure_firestore_connection
    async def add_contest(
        self, contest_real_id: int, contest_type, contest_name, contest_url
    ):
        contests_ref = client.collection("contests")
        query = contests_ref.where("contest_real_id", "==", contest_real_id).where(
            "type", "==", contest_type
        )
        contests = await query.get()

        for contest in contests:
            # contest_id is int, contest.id is str
            contest_id = int(contest.id)
            contest_results_query = client.collection("contest_results").where(
                "contest_id", "==", contest_id
            )
            contest_results = await contest_results_query.get()
            for result in contest_results:
                await result.reference.delete()
            await contests_ref.document(contest.id).delete()

        contest_data = {
            "contest_real_id": contest_real_id,
            "type": contest_type,
            "name": contest_name,
            "url": contest_url,
            "timestamp": int(time.time()),
        }

        # random 10 digit contest id
        contest_id = str(random.randint(10**9, (10**10) - 1))
        new_contest_ref = await contests_ref.add(contest_data, contest_id)

        self.contest_cache = None
        await self.set_cache_false("contests")

        return contest_id

    # @ensure_firestore_connection
    # async def add_contest_result(self, contestant_id, contest_id, rank, point):
    #     contest_results_ref = client.collection('contest_results')

    #     await contest_results_ref.add({
    #         'contestant_id': contestant_id,
    #         'contest_id': contest_id,
    #         'rank': rank,
    #         'point': point,
    #         'timestamp': int(time.time())
    #     })

    @ensure_firestore_connection
    async def add_contest_results(self, results, season_id=None, league_type=None):
        batch = client.batch()
        contest_results_ref = client.collection("contest_results")
        server_rank = 1
        for contestant_id, contest_id, rank, point in results:
            doc_ref = contest_results_ref.document()
            batch.set(
                doc_ref,
                {
                    "contestant_id": contestant_id,
                    "contest_id": int(contest_id),
                    "rank": rank,
                    "point": point,
                    "server_rank": server_rank,
                    "timestamp": int(time.time()),
                },
            )
            server_rank += 1
        await batch.commit()

        if not season_id or not league_type:
            return
        if (season_id, league_type) in self.leaderboard_cache:
            del self.leaderboard_cache[(season_id, league_type)]
            league_key = f"{league_type}S{season_id:02}"
            await self.set_cache_false(league_key)

    @ensure_firestore_connection
    async def get_season_results(self, season: int, league_type: str):
        if self.dbfor == "BOT":
            cache_ref = client.collection("bot_cache")
        else:
            cache_ref = client.collection("api_cache")
        league_key = f"{league_type}S{season:02}"
        cache_doc = await cache_ref.document(league_key).get()
        if (
            cache_doc.exists
            and cache_doc.to_dict().get("cached", False)
            and (season, league_type) in self.leaderboard_cache
        ):
            print("Using cache for leaderboard")
            return self.leaderboard_cache[(season, league_type)]

        leagues_ref = client.collection("leagues")
        query = (
            leagues_ref.where("season", "==", season)
            .where("type", "==", league_type)
            .limit(1)
        )
        league = await query.get()

        if not league:
            return []

        league_data = league[0].to_dict()
        start_time = league_data["season_start_time"]
        end_time = league_data.get("season_end_time", int(time.time()))

        if end_time == None:
            end_time = int(time.time())

        contest_results_ref = client.collection("contest_results")
        results = {}

        query = contest_results_ref.where("timestamp", ">=", start_time).where(
            "timestamp", "<=", end_time
        )
        batch_results = await query.get()

        if not batch_results:
            return []

        for result in batch_results:
            result_data = result.to_dict()
            contestant_id = int(result_data["contestant_id"])
            point = result_data["point"]

            results[contestant_id] = results.get(contestant_id, 0) + point

        league_contestants = await self.get_league_contestants()
        results = [
            (contestant_id, points)
            for contestant_id, points in results.items()
            if contestant_id in league_contestants
            and league_contestants[contestant_id].get("name", None)
            not in ["", "N/A", None]
        ]
        results.sort(key=lambda x: x[1], reverse=True)
        # assign rank enumerating from 1
        # if two players have the same points, they will have the same rank
        last_points = -1
        last_rank = 0
        for i, (contestant_id, points) in enumerate(results):
            if points != last_points:
                last_rank = i + 1
                last_points = points
            results[i] = (contestant_id, points, last_rank)

        # cache the leaderboard
        self.leaderboard_cache[(season, league_type)] = results
        if cache_doc.exists:
            await cache_ref.document(league_key).update({"cached": True})
        else:
            await cache_ref.document(league_key).set({"cached": True})

        return results

    @ensure_firestore_connection
    async def get_contestant_university(self, contestant_id):
        doc_ref = client.collection("league_contestants").document(str(contestant_id))
        doc = await doc_ref.get()
        return doc.get("university") if doc.exists else None

    @ensure_firestore_connection
    async def get_contestant_results(
        self, contestant_id, season=None, league_type="BPL"
    ):
        if not season:
            league = await self.get_current_season(league_type)
            if not league:
                return []
        else:
            league = await self.get_league(season, league_type)
            if not league:
                return []

        start_time = league["season_start_time"]
        end_time = league.get("season_end_time")
        if not end_time:
            end_time = int(time.time())

        contest_results_ref = client.collection("contest_results")
        query = (
            contest_results_ref.where("contestant_id", "==", contestant_id)
            .where("timestamp", ">=", start_time)
            .where("timestamp", "<=", end_time)
        )
        results = []

        batch_results = await query.get()

        for result in batch_results:
            result_data = result.to_dict()
            results.append(result_data)
        return results

    @ensure_firestore_connection
    async def get_league_contestants(self):
        # why is there no cache? I think we are mainly using the get_contestants method @Sajid?
        contestants_ref = client.collection("league_contestants")
        contestants = await contestants_ref.get()
        return {int(contestant.id): contestant.to_dict() for contestant in contestants}

    @ensure_firestore_connection
    async def get_contests(self):
        if self.dbfor == "BOT":
            cache_ref = client.collection("bot_cache")
        else:
            cache_ref = client.collection("api_cache")
        cache_doc = await cache_ref.document("contests").get()
        if (
            cache_doc.exists
            and cache_doc.to_dict().get("cached", False)
            and self.contest_cache
        ):
            print("Using cache for contests")
            return self.contest_cache
        contests_ref = client.collection("contests")
        contests = await contests_ref.get()
        contests = {int(contest.id): contest.to_dict() for contest in contests}
        self.contest_cache = contests
        if cache_doc.exists:
            await cache_ref.document("contests").update({"cached": True})
        else:
            await cache_ref.document("contests").set({"cached": True})
        return contests


class VjudgeDbConn:
    @ensure_firestore_connection
    async def add_vjudge_user(self, id, handle):
        doc_ref = client.collection("vjudge_users").document(str(id))
        await doc_ref.set({"handle": handle})

    @ensure_firestore_connection
    async def get_vjudge_user(self, id):
        doc_ref = client.collection("vjudge_users").document(str(id))
        doc = await doc_ref.get()
        return (id, doc.get("handle")) if doc.exists else None

    @ensure_firestore_connection
    async def get_vjudge_handle_from_id(self, id):
        doc_ref = client.collection("vjudge_users").document(str(id))
        doc = await doc_ref.get()
        return doc.get("handle") if doc.exists else None

    @ensure_firestore_connection
    async def get_all_vjudge_users(self):
        users_ref = client.collection("vjudge_users")
        users = await users_ref.get()
        return {int(user.id): user.to_dict()["handle"] for user in users}

    @ensure_firestore_connection
    async def get_id_from_vjudge_handle(self, handle):
        users_ref = client.collection("vjudge_users")
        query = users_ref.where("handle", "==", handle).limit(1)
        user = await query.get()
        return int(user[0].id) if user else None

    @ensure_firestore_connection
    async def remove_vjudge_user(self, id):
        doc_ref = client.collection("vjudge_users").document(str(id))
        await doc_ref.delete()


class XPDbConn:
    @ensure_firestore_connection
    async def add_user(self, id, level):
        doc_ref = client.collection("xp_users").document(str(id))
        await doc_ref.set({"level": level})

    @ensure_firestore_connection
    async def get_level(self, id):
        doc_ref = client.collection("xp_users").document(str(id))
        doc = await doc_ref.get()
        return doc.get("level") if doc.exists else 1

    @ensure_firestore_connection
    async def get_all_users(self):
        users_ref = client.collection("xp_users")
        users = await users_ref.get()
        return [(int(user.id), user.to_dict()["level"]) for user in users]


class CFDBConn:
    def __init__(self):
        self.contest_standings_cache = {}

    @ensure_firestore_connection
    async def get_contest_standings(self, contestId: int):
        if (
            contestId in self.contest_standings_cache
            and self.contest_standings_cache[contestId]
        ):
            print("Using cache for contest standings")
            return self.contest_standings_cache[contestId]
        doc_ref = client.collection("cf_standings").document(str(contestId))
        doc = await doc_ref.get()
        standing = doc.to_dict() if doc.exists else None
        if standing:
            self.contest_standings_cache[contestId] = standing
        return standing

    @ensure_firestore_connection
    async def save_contest_standings(self, contestId: int, standings: list):
        doc_ref = client.collection("cf_standings").document(str(contestId))
        await doc_ref.set(standings)
        self.contest_standings_cache[contestId] = standings


class CheatersDBConn:
    @ensure_firestore_connection
    async def add_cheater(
        self, name, university, cf_id, contest_title, contest_link, reason
    ):
        doc_ref = client.collection("cheaters").document()
        await doc_ref.set(
            {
                "cf_id": cf_id,
                "name": name,
                "university": university,
                "contest_title": contest_title,
                "contest_link": contest_link,
                "reason": reason,
                "timestamp": int(time.time()),
            }
        )

    @ensure_firestore_connection
    async def get_all_cheaters(self):
        cheaters_ref = client.collection("cheaters")
        cheaters = await cheaters_ref.get()
        return [cheater.to_dict() for cheater in cheaters]

    @ensure_firestore_connection
    async def get_cheating_history(self, cf_id):
        cheaters_ref = client.collection("cheaters")
        query = cheaters_ref.where("cf_id", "==", cf_id)
        cheaters = await query.get()
        return [cheater.to_dict() for cheater in cheaters]

    @ensure_firestore_connection
    async def apologize(self, cf_id):
        cheaters_ref = client.collection("cheaters")
        query = cheaters_ref.where("cf_id", "==", cf_id)
        cheaters = await query.get()
        # add has_apologized field to true for all reports
        batch = client.batch()
        for cheater in cheaters:
            batch.update(cheater.reference, {"has_apologized": True})
        await batch.commit()


print(__name__)


async def main():
    print("Firestore connection established.")
    league_db = LeagueDBConn()
    results = await league_db.get_season_results(1, "BPL")
    contestants = await league_db.get_league_contestants()
    # contestant_id, SUM(point) tuples
    # sort by points

    # get the ranklist
    ranklist = []
    for i, (contestant_id, points) in enumerate(results):
        ranklist.append((contestant_id, points, i + 1))

    # get the role of each contestant
    rolelist = []
    memberlist = []

    leaderboard_ranklist = []
    for contestant_id, points, _ in ranklist:
        if contestant_id not in contestants:
            print("missing:", contestant_id)
            continue
        # get or None
        uni = contestants[contestant_id].get("university", None)
        name = contestants[contestant_id].get("name", None)
        cf_handle = contestants[contestant_id].get("cf_handle", None)
        vjudge_handle = contestants[contestant_id].get("vjudge_handle", None)

        rank = len(leaderboard_ranklist) + 1
        leaderboard_ranklist.append((name, rank, points, cf_handle, vjudge_handle, uni))

    for i in range(20):
        print(leaderboard_ranklist[i])


if __name__ == "__main__":
    asyncio.run(main())
