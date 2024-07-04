import sys
import json
import asyncio
import aiohttp
from collections import defaultdict

async def get_points(session, contest_id: int):
    url = f"https://vjudge.net/contest/{contest_id}"
    async with session.get(url) as response:
        s = await response.text()
    s = s.encode(sys.stdout.encoding, errors='ignore').decode(sys.stdout.encoding)
    res = s.split(" pts</td>")
    res = [s[-3:] for s in res]
    res = [int(p) for p in res[:-1]]
    return res

async def vjudge_scraper(contest_id: int, penalty_const: int = 5):
    async with aiohttp.ClientSession() as session:
        rank_url = f'https://vjudge.net/contest/rank/single/{contest_id}'
        async with session.get(rank_url) as response:
            res = await response.json()
        
        points = await get_points(session, contest_id)
        sub_mp = defaultdict(list)
        
        for submission in res['submissions']:
            sub_mp[submission[0]].append(submission[1:])
        
        raw_result = []
        length = res['length'] / 1000
        
        for user_id in sub_mp:
            solved = set()
            penalties = defaultdict(int)
            sub_mp[user_id].sort(key=lambda x: x[2])
            
            total_penalty = 0
            
            subcnt = 0
            for (id, verdict, time, *_) in sub_mp[user_id]:
                if id in solved: continue
                if length < time: continue
                
                subcnt += 1
                if verdict == 0:
                    penalties[id] += penalty_const
                elif verdict == 1:
                    solved.add(id)
                    total_penalty += time + penalties[id] * 60
            
            if subcnt == 0: continue
            score = 0
            for id in solved:
                score += points[id]
            raw_result.append((user_id, score, len(solved), total_penalty))
        
        raw_result.sort(key=lambda x: (-x[1], x[3]))
        result = dict()
        
        for i, (user_id, score, solved, penalty) in enumerate(raw_result):
            result[i+1] = {          
                'user_id': user_id,
                'username': res['participants'][str(user_id)][0],
                'name': res['participants'][str(user_id)][1],
                'score': score,
                'solved': solved,
                'penalty': penalty
            }
        
        return result, res['title']

if __name__ == '__main__':
    import asyncio
    import time

    start = time.time()
    result, title = asyncio.run(vjudge_scraper(637048))
    # pretty print result
    print(title)
    print(json.dumps(result, indent=4))
    print(time.time() - start)
    # vjudge_html(637048)