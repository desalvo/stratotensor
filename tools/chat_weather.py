# SPDX-License-Identifier: EUPL-1.2
"""Bounded public daily forecasts for explicit places in a single chat turn."""
from datetime import datetime, timedelta, timezone
import hashlib
import json
import re
from urllib.parse import urlencode

from knowledge_web import fetch_page

GEO = "geocoding-api.open-meteo.com"
API = "api.open-meteo.com"
FIELDS = {"weather_code":"wmo code", "temperature_2m_min":"°C", "temperature_2m_max":"°C",
          "precipitation_probability_max":"%"}
PLACE = re.compile(r"[^\W\d_]+(?:[ '’-][^\W\d_]+){0,7}", re.UNICODE)
REQUEST = re.compile(
    r"(?:(?:dammi|dimmi|mostrami|vorrei|cerca|qual è|quali sono|mi dai|puoi darmi) )?(?:(?:il|le) )?"
    r"(?P<it>meteo|previsioni(?: meteo| del tempo)?|che tempo (?:fa|farà))\b"
    r"|(?:(?:what is|what's|show me|give me) )?(?:the )?(?:weather(?: forecast)?|forecast)\b",re.I)
DAY = re.compile(r"\b(?:(?:di|per) )?(oggi|domani|today|tomorrow)\b",re.I)
CONDITIONS = {
    (0,):("sereno","clear"), (1,):("prevalentemente sereno","mainly clear"),
    (2,):("parzialmente nuvoloso","partly cloudy"), (3,):("coperto","overcast"),
    (45,48):("nebbia","fog"), (51,53,55):("pioviggine","drizzle"),
    (56,57,66,67):("precipitazioni gelate","freezing precipitation"),
    (61,63,65):("pioggia","rain"), (71,73,75,77,85,86):("neve","snow"),
    (80,81,82):("rovesci","showers"), (95,96,99):("temporali","thunderstorms")}


def request_place(question):
    # The caller already checked the ordinary privacy, URL and offline rules.
    q=" ".join(question.split()).strip(" ?.!")
    match=REQUEST.match(q)
    if not match:
        return None
    tail=q[match.end():].strip()
    days=DAY.findall(tail)
    if len(days)>1:
        return None
    place=re.sub(r"^(?:a|ad|in|per|di|for|at) +","",DAY.sub("",tail).strip(),flags=re.I)
    if (len(place)>80 or not PLACE.fullmatch(place)
            or re.search(r"\b(?:qui|here|near|vicino|casa|via|viale|piazza|street|address|indirizzo|"
                         r"ieri|stasera|dopodomani|weekend|settimana|tonight|week|e|and)\b",place,re.I)):
        return None
    return place, int(bool(days) and days[0].lower() in ("tomorrow","domani")), bool(match["it"])


def read_json(host, path, params, policy):
    url="https://"+host+"/v1/"+path+"?"+urlencode(params)
    raw=fetch_page(url,policy,search_media="application/json")[0]
    if len(raw)>65536:
        raise ValueError("weather length")
    data=json.loads(raw)
    if not isinstance(data,dict) or data.get("error"):
        raise ValueError("weather response")
    return url,data


def words(label):
    return re.findall(r"[^\W\d_]+",label.casefold())


def locate(place, italian, policy):
    def lookup(name):
        _,data=read_json(GEO,"search",dict(language="it" if italian else "en",count=10,name=name),policy)
        rows=data.get("results",[])
        if not isinstance(rows,list) or len(rows)>10:
            raise ValueError("weather locations")
        return [r for r in rows if isinstance(r,dict) and isinstance(r.get("name"),str)
                and len(r["name"])<=80 and PLACE.fullmatch(r["name"])]

    def matching(rows,name):
        return [r for r in rows if words(r["name"])==words(name)
                or re.fullmatch(re.escape(name)+r" (?:I|II|III|IV|V)",r["name"],re.I)]

    matches=matching(lookup(place),place)
    if matches:
        return matches
    # The municipality can appear only in the administrative fields.
    parts=re.split(r" di ",place,maxsplit=1,flags=re.I)
    if len(parts)!=2:
        return []
    name,area=parts
    results=[]
    for row in matching(lookup(name),name):
        labels=[row.get(key) for key in ("admin3","admin4","admin2","admin1")]
        if any(isinstance(v,str) and (" "+" ".join(words(area))+" ") in
               (" "+" ".join(words(v))+" ") for v in labels):
            results.append(row)
    return results


def number(value, lower, upper):
    if type(value) not in (float,int) or not lower<=value<=upper:
        raise ValueError("weather range")
    return value


def point_label(row):
    labels=[row["name"]]
    for key in ("admin3","admin2","admin1","country_code"):
        label=row.get(key)
        if isinstance(label,str) and len(label)<=65 and PLACE.fullmatch(label) and label not in labels:
            labels.append(label)
    return ", ".join(labels)


def forecast(policy, request, choice=None):
    place,day,it=request
    # Re-resolve on selection under the current policy. An opaque identifier
    # can only select a current result, never supply a URL or coordinates.
    points={}
    for candidate in locate(place,it,policy):
        lat=number(candidate.get("latitude"),-90,90)
        lon=number(candidate.get("longitude"),-180,180)
        label=point_label(candidate)
        key=hashlib.sha256(json.dumps([label,lat,lon]).encode()).hexdigest()[:24]
        points[key]=(candidate,label)
    if not points:
        return None
    if choice not in points and (choice is not None or len(points)>1):
        choices=[]
        for key,(row,label) in points.items():
            if sum(v[1]==label for v in points.values())>1:
                label+=f' ({row["latitude"]}, {row["longitude"]})'
            choices.append(dict(id=key,label=label))
        return dict(status="clarify",engine="open-meteo",language="it" if it else "en",
                    choices=choices,hits=[])
    row,point=points[choice] if choice else next(iter(points.values()))
    params=dict(latitude=number(row.get("latitude"),-90,90),longitude=number(row.get("longitude"),-180,180),
                daily=",".join(FIELDS),timezone="auto",forecast_days=day+1)
    url,data=read_json(API,"forecast",params,policy)
    offset=number(data.get("utc_offset_seconds"),-43200,50400)
    date=(datetime.now(timezone.utc)+timedelta(seconds=offset,days=day)).date().isoformat()
    daily=data["daily"]
    if daily["time"][day]!=date or any(data["daily_units"][k]!=unit for k,unit in FIELDS.items()):
        raise ValueError("weather date or units")
    code,low,high,rain=(daily[k][day] for k in FIELDS)
    number(low,-100,70)
    number(high,low,70)
    number(rain,0,100)
    condition=next((v[0 if it else 1] for keys,v in CONDITIONS.items() if type(code) is int and code in keys),None)
    if not condition:
        raise ValueError("weather code")
    if it:
        text=(f"Previsione giornaliera per il punto {point}, {date} locale. {condition.capitalize()}, "
              f"minima {low} °C, massima {high} °C, probabilità massima di precipitazioni {rain}%.")
    else:
        text=(f"Daily forecast for {point}, {date} local time. {condition.capitalize()}, "
              f"low {low} °C, high {high} °C, maximum precipitation probability {rain}%.")
    hit=dict(url=url,text=text+" Open-Meteo (CC BY 4.0) · GeoNames.",score=1)
    return dict(status="found",engine="open-meteo",hits=[hit])
