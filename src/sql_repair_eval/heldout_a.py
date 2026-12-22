"""Procedural Wave A references. Inputs follow the public DDL column order."""
from collections import Counter, defaultdict


def group(rows):
    groups = defaultdict(list)
    for key, *rest in rows:
        groups[key].append(rest)
    return groups


def winners(pairs):
    result = {}
    for key, candidate in pairs:
        if key not in result or candidate > result[key]:
            result[key] = candidate
    return result


def split(total, weights):
    denominator = sum(weights.values())
    if not total:
        return dict.fromkeys(weights, 0)
    parts = {k: divmod(total*w, denominator) for k, w in weights.items()}
    extra = total - sum(q for q, r in parts.values())
    order = sorted(parts, key=lambda k: (-parts[k][1], k))
    return {k: parts[k][0] + int(i < extra) for i, k in enumerate(order)}


def seconds(spans, key):
    return {t for *prefix, a, b in spans if prefix == key for t in range(a, b)}


def lookup(rows, key, time):
    return next((v for k, a, b, v in rows if k == key and a <= time < b), None)


def compute(task_id: str, tables: dict) -> list[list]:
    t = tables
    out = []
    sums = Counter()
    if task_id == 'test_01':
        cutoff = dict(t['pipelines'])
        best = winners(((p,s), (v,i,size)) for p,s,i,v,ts,c,q,size in t['builds']
                       if ts <= cutoff[p] and not c and not q)
        out = [[p,s,i,v,size] for (p,s),(v,i,size) in best.items()]

    elif task_id == 'test_02':
        for m, in t['merchants']:
            amounts = []
            for events in group(row[1:] for row in t['events'] if row[0]==m).values():
                first = min((e for e in events if e[2]=='capture'), default=None)
                if first and not any(k=='void' and first[0]<=ts<=first[0]+600
                                     for ts,seq,k,amt in events):
                    amounts.append(first[3])
            out.append([m,len(amounts),sum(amounts)])

    elif task_id == 'test_03':
        for currency,i,r,ts,amt in t['sale']:
            rate = max(((a,rev,v) for c,a,rev,active,v in t['rates']
                        if c==currency and active and a<=ts), default=None)
            tax = lookup(t['tax'],r,ts)
            if rate and tax is not None:
                net = amt*rate[2]//1000
                sums[r] += net + net*tax//10000
        out = list(map(list,sums.items()))

    elif task_id == 'test_04':
        for i,n,minimum,h in t['clusters']:
            down = Counter()
            for r in range(1,n+1):
                down.update(seconds(t['outages'],[i,r])-seconds(t['maintenance'],[i,r]))
            out.append([i,sum(n-down[s]<minimum for s in range(h))])

    elif task_id == 'test_05':
        for d,inflow,rev in t['deals']:
            cash = max(0,inflow-rev)
            for tier in (1,2):
                claims = {i:c for deal,i,k,c in t['tranches'] if deal==d and k==tier}
                payment = min(cash,sum(claims.values()))
                cash -= payment
                out.extend([d,i,v] for i,v in split(payment,claims).items())

    elif task_id == 'test_06':
        for p,head,author in t['pulls']:
            touched = {d for pr,d in t['touch'] if p==pr}
            votes = winners(((d,u),(ts,s,v)) for pr,d,u,sha,ts,s,v in t['votes']
                            if pr==p and sha==head and d in touched and u!=author
                            and [d,u] in t['owners'])
            covered = {d for (d,u),(_,_,v) in votes.items() if v==1}
            blocks = sum(v==-1 for _,_,v in votes.values())
            out.append([p,len(covered),blocks,int(covered==touched and blocks==0)])

    elif task_id == 'test_07':
        for service,cut in t['services']:
            votes = winners(((r,stage),(ts,i,state)) for x,r,stage,i,ts,state in t['checks']
                            if x==service and ts<=cut)
            passed = {k for k,v in votes.items() if v[-1]=='pass'}
            good = [r for r,stage in passed if stage=='canary' and (r,'staging') in passed]
            if good:
                out.append([service,max(good)])

    elif task_id == 'test_08':
        for q,cap in t['queues']:
            successes = retries = 0
            for job_queue,j,deadline in t['jobs']:
                if job_queue!=q:
                    continue
                rows = [row[2:] for row in t['attempts'] if row[:2]==[q,j]]
                if (any(k=='ok' and ts<=deadline for a,ts,k in rows)
                        and not any(k=='abort' for a,ts,k in rows)):
                    successes += 1
                else:
                    retries += min(cap,len({a for a,ts,k in rows if k in ('fail','expired')
                                            or (k=='ok' and ts>deadline)}))
            out.append([q,successes,retries])

    elif task_id == 'test_09':
        for team,i,ts in t['incident']:
            override = max(((p,j,v) for x,j,a,b,p,v in t['override']
                            if x==team and a<=ts<b),default=None)
            responder = override[2] if override else lookup(t['schedule'],team,ts) or 0
            sums[team,responder] += 1
        out = [[x,y,n] for (x,y),n in sums.items()]

    elif task_id == 'test_10':
        for i, in t['services']:
            down = (seconds(t['outages'],[i])-seconds(t['maintenance'],[i])) & set(range(200))
            out.append([i,len(down)+2*len(down & seconds(t['peak_windows'],[i]))])

    elif task_id == 'test_11':
        for rep,threshold,low,high in t['reps']:
            def value(volume):
                return min(volume,threshold)*low + max(0,volume-threshold)*high
            volume = 0
            for ts,s,k,amt in sorted(group(t['events'])[rep]):
                end = max(0,volume-amt) if k else volume+amt
                cents = abs(value(end)-value(volume))//10000
                out.append([rep,ts,s,end,-cents if k else cents])
                volume = end

    elif task_id == 'test_12':
        for p,a,b,ttl,need in t['polls']:
            votes = winners((u,(ts,s,v)) for x,u,ts,s,v in t['votes']
                            if x==p and a<=ts<=b and [p,u,1] in t['roster'])
            count = Counter(v for ts,s,v in votes.values() if b-ts<=ttl)
            out.append([p,count[1],count[-1],int(count[1]>=need)])

    elif task_id == 'test_13':
        for c,cut in t['clusters']:
            parts = group(row[1:] for row in t['points'] if row[0]==c and row[4]<=cut and not row[5])
            for p,points in parts.items():
                full = max(((ts,i,u) for i,k,ts,bad,u in points if k=='full'),default=None)
                if not full or any(x==c and y==p and full[0]<ts<=cut for x,y,ts in t['tombs']):
                    continue
                deltas = [u for i,k,ts,bad,u in points if k=='delta' and ts>full[0]]
                out.append([c,p,full[1],len(deltas),full[2]+sum(deltas)])

    elif task_id == 'test_14':
        for i,lag,threshold in t['sensors']:
            readings = winners((ts,(s,v)) for x,ts,s,ingest,v in t['readings']
                               if x==i and ingest-ts<=lag)
            previous = None
            runs = 0
            for ts,(s,v) in sorted(readings.items()):
                if v>=threshold:
                    if previous is None or ts-previous>60:
                        runs += 1
                    previous = ts
                else:
                    previous = None
            out.append([i,runs])

    elif task_id == 'test_15':
        current = winners(((u,a),(r,b,c)) for u,a,b,r,c in t['membership'])
        membership = [(u,a,b,c) for (u,a),(r,b,c) in current.items()]
        for u,i,ts,value in t['event']:
            variant = lookup(t['user_overrides'],u,ts)
            if variant is None:
                variant = lookup(t['rollout'],lookup(membership,u,ts),ts)
            if variant is not None:
                sums[variant] += value
        out = list(map(list,sums.items()))

    elif task_id == 'test_16':
        for i,p,b in t['services']:
            deps = seconds(t['outages'],[p]) & seconds(t['outages'],[b])
            out.append([i,len((seconds(t['outages'],[i])|deps)-seconds(t['maintenance'],[i]))])

    elif task_id == 'test_17':
        for g,budget in t['grants']:
            teams = [(i,f,w) for x,i,active,f,w in t['teams'] if x==g and active]
            if not teams:
                continue
            floors = {i:f for i,f,w in teams}
            surplus = budget-sum(floors.values())
            if surplus<0:
                awards = split(budget,floors)
            else:
                weights = {i:w for i,f,w in teams}
                if not any(weights.values()):
                    weights = dict.fromkeys(weights,1)
                bonus = split(surplus,weights)
                awards = {i:f+bonus[i] for i,f in floors.items()}
            out.extend([g,i,v] for i,v in awards.items())

    elif task_id == 'test_18':
        for m,chair,minimum in t['motions']:
            votes = winners((u,(ts,s,v)) for x,u,ts,s,v in t['votes']
                            if x==m and v is not None and [m,u] not in t['recusals'])
            yes = sum(v==1 for ts,s,v in votes.values())
            no = len(votes)-yes
            decision = yes-no or votes.get(chair,(0,0,0))[-1]
            outcome = 'no_quorum' if len(votes)<minimum else (
                'passed' if decision>0 else 'failed' if decision<0 else 'tied')
            out.append([m,yes,no,outcome])

    elif task_id == 'test_19':
        for g,cut in t['fleet']:
            boot = max(((ts,i,v) for x,i,ts,active,v in t['boots']
                        if x==g and active and ts<=cut),default=None)
            if boot:
                best = winners((c,(e,i)) for x,c,i,e,ts,recalled,minimum in t['firmware']
                               if x==g and ts<=cut and not recalled and minimum<=boot[2])
                out.extend([g,c,i,e] for c,(e,i) in best.items())

    elif task_id == 'test_20':
        for ledger, in t['ledgers']:
            total = 0
            for tx,amount in group(t['deals'])[ledger]:
                shards = group(row[2:] for row in t['events'] if row[:2]==[ledger,tx])
                if shards and all(any(k=='prepare' and ok for ts,k,ok in events)
                                  and any(k=='commit' for ts,k,ok in events)
                                  and not any(k=='abort' for ts,k,ok in events)
                                  for events in shards.values()):
                    total += amount
            out.append([ledger,total])

    elif task_id == 'test_21':
        for cust,i,ts,audit,units in t['usage']:
            tier = max(((a,b,v) for c,a,b,v in t['tiers']
                        if c==cust and a<=ts and b<=audit),default=None)
            if tier:
                sums[cust] += units*tier[-1]
        out = list(map(list,sums.items()))

    elif task_id == 'test_22':
        for i,minimum in t['services']:
            down = seconds(t['outages'],[i])-seconds(t['maintenance'],[i])
            lengths = []
            for s in sorted(down):
                if s-1 not in down:
                    lengths.append(0)
                lengths[-1] += 1
            incidents = [n for n in lengths if n>=minimum]
            out.append([i,len(incidents),sum(incidents)])

    elif task_id == 'test_23':
        for account,bps in t['accounts']:
            reserve = avail = 0
            for ts,s,k,amt in sorted(group(t['entries'])[account]):
                if k==0:
                    hold = amt*bps//10000
                    reserve += hold
                    avail += amt-hold
                else:
                    used = min(reserve,amt)
                    reserve -= used
                    avail += used-amt if k==1 else used
            out.append([account,reserve,avail])

    elif task_id == 'test_24':
        staff = {u:level for u,level,active in t['staff'] if active}
        for i,r,requester,amount in t['requests']:
            votes = winners((u,(ts,s,v)) for x,u,rev,ts,s,v in t['votes']
                            if x==i and r==rev and u!=requester and u in staff)
            small = amount<=1000
            count = Counter(v for u,(_,_,v) in votes.items() if staff[u]==2 or (small and v==1))
            a,o,b = count[1],count[-1],count[-2]
            enough = a>=1 if small else a>=2 and a>o
            out.append([i,a,o,b,int(not b and enough)])
    else:
        raise ValueError(task_id)
    return sorted(out)
