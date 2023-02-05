import json
import requests

from collections import defaultdict

def vjudge_scraper(url: str, penalty_const: int = 5):
    contest_id = url.split('/')[-1].split('#')[0]

    rank_url = f'https://vjudge.net/contest/rank/single/{contest_id}'
    res = requests.get(rank_url).json()
    
    sub_mp = defaultdict(list)
    
    for submission in res['submissions']:
        sub_mp[submission[0]].append(submission[1:])

    raw_result = []
    length = res['length'] / 1000

    for user_id in sub_mp:
        solved = set()
        penalties = defaultdict(int)
        
        total_penalty = 0
        
        for (id, verdict, time, *_) in sub_mp[user_id]:
            if id in solved: continue
            if length < time: continue
            
            if verdict == 0:
                penalties[id] += penalty_const
            elif verdict == 1:
                solved.add(id)
                total_penalty += time + penalties[id] * 60
        
        raw_result.append((user_id, len(solved), total_penalty))
        
    raw_result.sort(key=lambda x: (-x[1], x[2]))

    result = dict()
    
    for i, (user_id, solved, penalty) in enumerate(raw_result):
        result[i+1] = {          
            'user_id': user_id,
            'username': res['participants'][str(user_id)][0],
            'name': res['participants'][str(user_id)][1],
            'solved': solved,
            'penalty': penalty
        }
    
    return result


res = vjudge_scraper('https://vjudge.net/contest/536678#rank')
print(json.dumps(res, indent=4))