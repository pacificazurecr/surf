"""Publish a complete NOAA forecast only after validation."""
import datetime as dt, json, time, math, urllib.request as http
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import eccodes as ec
UTC=dt.timezone.utc
def get(url,span=None):
    headers={'User-Agent':'PacificAzure-forecast/1.0'}
    if span: headers['Range']='bytes=%d-%d'%span
    for n in range(4):
        try:
            with http.urlopen(http.Request(url,headers=headers),timeout=35) as res:
                b=res.read()
                if span and (res.status!=206 or len(b)!=span[1]-span[0]+1): raise ValueError('range')
                return b
        except Exception:
            if n==3: raise
            time.sleep(2**n)
def url(h):
    return cycle.strftime('https://noaa-gfs-bdp-pds.s3.amazonaws.com/gfs.%Y%m%d/%H/wave/gridded/gfswave.t%Hz.global.0p25.')+f'f{h:03}.grib2'
def read(h):
    u=url(h)
    rows=[line.split(':') for line in get(u+'.idx').decode().splitlines() if line]
    values=[]
    for key in ['WIND','WDIR','SWELL','SWPER','SWDIR']:
        i=next(i for i,r in enumerate(rows) if r[3]==key and r[4]==('surface' if key.startswith('W') else '1 in sequence'))
        msg=get(u,(int(rows[i][1]),int(rows[i+1][1])-1))
        g=ec.codes_new_from_message(msg)
        try:
            v=ec.codes_grib_find_nearest(g,9.5,274.75)[0]['value']
            if not 0<=v<=360 or v==ec.codes_get(g,'missingValue'): raise ValueError((h,key,v))
            values.append(round(v*3.6 if key=='WIND' else v,2))
        finally: ec.codes_release(g)
    print(h,values,flush=True)
    return values
if __name__=='__main__':
    cycle=dt.datetime.fromtimestamp((int(time.time())-5*3600)//21600*21600,UTC)
    print(cycle,flush=True)
    with ThreadPoolExecutor(6) as pool:
        rows=list(pool.map(read,range(4,74)))
def build(cycle_s,rows):
    times=[cycle_s+i*3600 for i in range(4,len(rows)+4)]
    date=dt.datetime.fromtimestamp(cycle_s-86400,UTC).strftime('%Y%m%d')
    tides=[]
    try:
        u='https://api.tidesandcurrents.noaa.gov/api/prod/datagetter?product=predictions&application=PacificAzure&begin_date='+date+'&range=144&datum=MSL&station=9684403&time_zone=gmt&units=metric&interval=hilo&format=json'
        for p in json.loads(get(u))['predictions']:
            t=int(dt.datetime.strptime(p['t'],'%Y-%m-%d %H:%M').replace(tzinfo=UTC).timestamp())
            if p['type'] in ('H','L'): tides.append([t,p['type']])
    except Exception as e:
        tides=[]
        print('Tide unavailable',e)
    speed,wind,swell,period,direction=zip(*rows)
    d=dict(at=cycle_s*1000,m=dict(time=times,swell_wave_height=swell,swell_wave_direction=direction,swell_wave_period=period),tides=sorted(tides),w=dict(time=times,wind_speed_10m=speed,wind_direction_10m=wind))
    if len(rows)!=70 or times[-1]<time.time()+48*3600: raise ValueError('Incomplete coverage')
    Path('forecast.json').write_text(json.dumps(d,allow_nan=False))
if __name__=='__main__':
    build(int(cycle.timestamp()),rows)
