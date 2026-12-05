"""Career fairs and the Resource Center.

Fairs live one per file in content/career-fairs/*.json. The weekly Claude
run adds and removes them (as a pull request Keiandra approves), and the
team can add one by hand in /admin → Career Fairs. Nothing here invents a
fair: a file without a date, a name and a link to the organizer's own page
is skipped, and a fair whose day has passed drops off by itself.

This builds:
  /resources                   the Resource Center hub
  /career-fairs                ZIP search (in the browser) + what's coming up
  /career-fairs/<state>        one page per state: its fairs (as HTML Google
                               can read) and the state's official help
  /data/career-fairs.json      what the ZIP search reads
"""
import datetime
import html as htmllib
import json
import pathlib
import re

ROOT = pathlib.Path(__file__).parent.parent
FAIRS = ROOT / "content" / "career-fairs"
STATES_FILE = ROOT / "content" / "state-resources.json"
ZIPS_FILE = ROOT / "content" / "zips.json"  # ZIP → [lat, lon, state], from the zipcodes package (BSD; see static/data/zips-LICENSE.txt)

FORMATS = ("In person", "Virtual", "Hybrid")
AUDIENCES = ("General", "Veterans & military", "College & entry level", "Healthcare", "Tech & engineering",
             "Government", "Diversity", "Trades & manufacturing", "Other")
DOMAIN = "https://k3professionalservices.com"

esc = htmllib.escape


def slug(text):
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")


def today_eastern():
    # Eastern is UTC-5 or -4; for "has this day passed", UTC-5 is close enough
    # and errs towards keeping a fair listed on its own evening.
    return (datetime.datetime.utcnow() - datetime.timedelta(hours=5)).date()


def nice(iso):
    d = datetime.date.fromisoformat(iso)
    return d.strftime("%a, %b ") + str(d.day) + d.strftime(", %Y")


def load_states():
    data = json.loads(STATES_FILE.read_text(encoding="utf-8"))
    states = sorted(data["states"], key=lambda s: s["name"])
    for s in states:
        s["slug"] = slug(s["name"])
    return states, data.get("_checked", "")


def load_fairs(states, today=None):
    """Upcoming fairs, soonest first, each checked for what a listing needs."""
    today = today or today_eastern()
    codes = {s["code"] for s in states}
    zips = json.loads(ZIPS_FILE.read_text(encoding="utf-8")) if ZIPS_FILE.exists() else {}
    fairs = []
    for f in sorted(FAIRS.glob("*.json")) if FAIRS.exists() else []:
        try:
            fair = json.loads(f.read_text(encoding="utf-8"))
        except ValueError:
            print("skipped unreadable career fair", f.name)
            continue
        problems = []
        name, url = str(fair.get("name", "")).strip(), str(fair.get("url", "")).strip()
        try:
            start = datetime.date.fromisoformat(str(fair.get("date", "")))
            end = datetime.date.fromisoformat(str(fair["end_date"])) if fair.get("end_date") else start
        except ValueError:
            start = end = None
            problems.append("date")
        if not name:
            problems.append("name")
        if not url.startswith("https://") and not url.startswith("http://"):
            problems.append("url")
        fmt = fair.get("format") if fair.get("format") in FORMATS else None
        if not fmt:
            problems.append("format")
        state = str(fair.get("state", "")).strip().upper()
        if fmt != "Virtual" and state not in codes:
            problems.append("state")
        if fair.get("approved") is False:
            continue  # a submission waiting for review
        if problems:
            print(f"skipped career fair {f.name}: missing or wrong {', '.join(problems)}")
            continue
        if end < today:
            continue
        z = str(fair.get("zip", "")).strip()[:5]
        loc = zips.get(z)
        audience = fair.get("audience") if fair.get("audience") in AUDIENCES else "General"
        fairs.append({
            "id": f.stem, "name": name, "organizer": str(fair.get("organizer", "")).strip(),
            "date": start.isoformat(), "end_date": end.isoformat() if end != start else "",
            "time": str(fair.get("time", "")).strip(), "format": fmt, "audience": audience,
            "venue": str(fair.get("venue", "")).strip(), "address": str(fair.get("address", "")).strip(),
            "city": str(fair.get("city", "")).strip(), "state": state if state in codes else "",
            "zip": z, "lat": loc[0] if loc else None, "lon": loc[1] if loc else None,
            "url": url, "cost": str(fair.get("cost", "")).strip(), "checked": str(fair.get("checked", "")).strip(),
        })
    fairs.sort(key=lambda x: (x["date"], x["name"]))
    return fairs


def where(f):
    if f["format"] == "Virtual":
        return "Online"
    bits = [f["venue"], ", ".join(b for b in (f["city"], f["state"]) if b)]
    return " · ".join(b for b in bits if b)


def fair_card(f):
    when = nice(f["date"]) + (f" – {nice(f['end_date'])}" if f["end_date"] else "")
    meta = " · ".join(x for x in (f["time"], f["format"] if f["format"] != "In person" else "", f["audience"] if f["audience"] != "General" else "") if x)
    return f'''      <article class="card fair">
        <span class="tag">{esc(when)}</span>
        <h3><a href="{esc(f["url"])}" rel="noopener" target="_blank">{esc(f["name"])}</a></h3>
        <p class="fair-where">{esc(where(f))}</p>
        {f'<p class="small">{esc(meta)}</p>' if meta else ""}
        {f'<p class="small">Hosted by {esc(f["organizer"])}{" · " + esc(f["cost"]) if f["cost"] else ""}</p>' if f["organizer"] or f["cost"] else ""}
        <p class="fair-links"><a href="{esc(f["url"])}" rel="noopener" target="_blank">Details &amp; registration</a></p>
      </article>'''


def event_schema(f):
    mode = {"In person": "OfflineEventAttendanceMode", "Virtual": "OnlineEventAttendanceMode",
            "Hybrid": "MixedEventAttendanceMode"}[f["format"]]
    if f["format"] == "Virtual":
        location = {"@type": "VirtualLocation", "url": f["url"]}
    else:
        location = {"@type": "Place", "name": f["venue"] or f["city"],
                    "address": {"@type": "PostalAddress", "streetAddress": f["address"], "addressLocality": f["city"],
                                "addressRegion": f["state"], "postalCode": f["zip"], "addressCountry": "US"}}
    node = {"@type": "Event", "name": f["name"], "startDate": f["date"], "endDate": f["end_date"] or f["date"],
            "eventAttendanceMode": "https://schema.org/" + mode, "eventStatus": "https://schema.org/EventScheduled",
            "location": location, "url": f["url"]}
    if f["organizer"]:
        node["organizer"] = {"@type": "Organization", "name": f["organizer"]}
    if "free" in f["cost"].lower():
        node["isAccessibleForFree"] = True
    return node


def schema_block(nodes):
    if not nodes:
        return ""
    data = json.dumps({"@context": "https://schema.org", "@graph": nodes}, ensure_ascii=False, indent=1)
    return f'<script type="application/ld+json">\n{data}\n</script>\n'


PREP = """<section class="dark">
  <div class="container center narrow">
    <h2>Going to a Job Fair? Walk In Ready.</h2>
    <p class="lead" style="margin:0 auto">Recruiters spend about a minute with each person. Make sure your resume does the talking: score it free before you go, or book a free 15-minute call and we'll help you plan what to say.</p>
    <div class="btn-row">
      <a class="btn btn-gold" href="{{ATS}}">Score Your Resume Free</a>
      <a class="btn btn-outline" href="{{BOOK}}">Book a Free 15-Minute Call</a>
    </div>
  </div>
</section>"""

SUBMIT = """<section class="tint" id="submit">
  <div class="container narrow">
    <div class="section-head center">
      <span class="eyebrow">Hosting a Career Fair?</span>
      <h2>Add Your Event, Free</h2>
      <p class="lead">Employers, colleges, workforce boards and organizers: send us your job or career fair and we'll list it after a quick check. Free to list, free for job seekers to find.</p>
    </div>
    <form class="card" action="mailto:general@k3professionalservices.com?subject=Career%20fair%20to%20list" method="post" enctype="text/plain">
      <div class="field"><label for="cf-name">Event name *</label><input type="text" id="cf-name" name="Event name" required></div>
      <div class="field"><label for="cf-date">Date and time *</label><input type="text" id="cf-date" name="Date and time" required placeholder="e.g. March 12, 2027, 10 AM to 2 PM ET"></div>
      <div class="field"><label for="cf-where">Address, or "virtual" *</label><input type="text" id="cf-where" name="Where" required placeholder="Venue, street, city, state, ZIP"></div>
      <div class="field"><label for="cf-url">Link to the official event page *</label><input type="url" id="cf-url" name="Event page" required placeholder="https://"></div>
      <div class="field"><label for="cf-org">Organizer and your email *</label><input type="text" id="cf-org" name="Organizer and contact" required></div>
      <button class="btn btn-green" type="submit">Send Event</button>
    </form>
  </div>
</section>"""


def zip_search(compact=False):
    return f"""<form class="card fair-search" id="fair-search" action="/career-fairs" method="get" role="search">
      <div class="fair-search-row">
        <div class="field"><label for="fs-zip">Your ZIP code</label><input id="fs-zip" name="zip" inputmode="numeric" pattern="[0-9]{{5}}" maxlength="5" placeholder="e.g. 32901" required></div>
        <div class="field"><label for="fs-r">Within</label><select id="fs-r" name="r"><option value="25">25 miles</option><option value="50" selected>50 miles</option><option value="100">100 miles</option><option value="250">250 miles</option></select></div>
        {"" if compact else '''<div class="field"><label for="fs-a">Type</label><select id="fs-a" name="a"><option value="">All fairs</option>''' + "".join(f'<option>{esc(a)}</option>' for a in AUDIENCES) + "</select></div>"}
        <button class="btn btn-green" type="submit">Find Fairs</button>
      </div>
    </form>"""


SEARCH_SCRIPT = """<script>
/* ZIP search: the browser reads two small files and does the maths. Nothing about the
   visitor is sent anywhere; the ZIP stays on their device. */
(function(){
  var form=document.getElementById('fair-search'), out=document.getElementById('fair-results');
  if(!form||!out) return;
  var q=new URLSearchParams(location.search);
  ['zip','r','a'].forEach(function(k){var el=form.elements[k]; if(el&&q.get(k)) el.value=q.get(k);});
  function e(s){return String(s).replace(/[&<>"']/g,function(c){return {'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c];});}
  function miles(a,b,c,d){var r=Math.PI/180,x=Math.sin((c-a)*r/2),y=Math.sin((d-b)*r/2);
    var h=x*x+Math.cos(a*r)*Math.cos(c*r)*y*y; return 3959*2*Math.asin(Math.sqrt(h));}
  function nice(iso){var d=new Date(iso+'T12:00:00Z');return d.toLocaleDateString('en-US',{weekday:'short',month:'short',day:'numeric',year:'numeric',timeZone:'UTC'});}
  function card(f,dist){
    var when=nice(f.date)+(f.end_date?' – '+nice(f.end_date):'');
    var where=f.format==='Virtual'?'Online':[f.venue,[f.city,f.state].filter(Boolean).join(', ')].filter(Boolean).join(' · ');
    var meta=[f.time,f.format!=='In person'?f.format:'',f.audience!=='General'?f.audience:'',dist!=null?Math.round(dist)+' miles away':''].filter(Boolean).join(' · ');
    return '<article class="card fair"><span class="tag">'+e(when)+'</span><h3><a href="'+e(f.url)+'" rel="noopener" target="_blank">'+e(f.name)+'</a></h3>'+
      '<p class="fair-where">'+e(where)+'</p>'+(meta?'<p class="small">'+e(meta)+'</p>':'')+
      '<p class="fair-links"><a href="'+e(f.url)+'" rel="noopener" target="_blank">Details &amp; registration</a></p></article>';
  }
  var cache=null;
  function load(){ if(cache) return cache;
    cache=Promise.all([fetch('/data/zips.json').then(function(r){return r.json();}),fetch('/data/career-fairs.json').then(function(r){return r.json();})]);
    return cache; }
  function run(){
    var zip=(form.elements.zip.value||'').trim(), r=+form.elements.r.value||50, a=form.elements.a?form.elements.a.value:'';
    if(!/^[0-9]{5}$/.test(zip)){out.innerHTML='<p class="center">Enter a 5-digit ZIP code.</p>';return;}
    out.innerHTML='<p class="center">Searching…</p>';
    load().then(function(res){
      var zips=res[0], fairs=res[1].fairs, here=zips[zip];
      if(!here){out.innerHTML='<p class="center">We don\\'t recognize ZIP '+e(zip)+'. Check it and try again, or pick your state below.</p>';return;}
      var match=function(f){return !a||f.audience===a;};
      var near=fairs.filter(function(f){return f.format!=='Virtual'&&f.lat!=null&&match(f);})
        .map(function(f){return {f:f,d:miles(here[0],here[1],f.lat,f.lon)};})
        .filter(function(x){return x.d<=r;}).sort(function(x,y){return x.f.date<y.f.date?-1:x.f.date>y.f.date?1:x.d-y.d;});
      var online=fairs.filter(function(f){return f.format==='Virtual'&&match(f);});
      var html='<h2 class="center">'+near.length+' fair'+(near.length===1?'':'s')+' within '+r+' miles of '+e(zip)+'</h2>';
      html+=near.length?'<div class="grid g3">'+near.map(function(x){return card(x.f,x.d);}).join('')+'</div>'
        :'<p class="center">Nothing listed that close yet. Try a wider distance, see your <a href="/career-fairs/'+e(here[3]||'')+'">state page</a>, or join a virtual fair below.</p>';
      if(online.length) html+='<h2 class="center" style="margin-top:48px">Virtual fairs you can join from anywhere</h2><div class="grid g3">'+online.map(function(f){return card(f,null);}).join('')+'</div>';
      out.innerHTML=html;
      try{history.replaceState(null,'','?'+new URLSearchParams({zip:zip,r:r,a:a}).toString().replace(/&a=$/,''));}catch(err){}
    }).catch(function(){out.innerHTML='<p class="center">The search couldn\\'t load. Refresh the page and try again.</p>';});
  }
  form.addEventListener('submit',function(ev){ev.preventDefault();run();});
  if(q.get('zip')) run();
})();
</script>"""


def build(write_page, sitemap, built, out):
    states, checked = load_states()
    by_code = {s["code"]: s for s in states}
    fairs = load_fairs(states)
    virtual = [f for f in fairs if f["format"] == "Virtual"]
    latest = max([f["checked"] for f in fairs if f["checked"]] + [built])

    # What the ZIP search reads. State slugs ride along so "see your state page" can link.
    zips = json.loads(ZIPS_FILE.read_text(encoding="utf-8")) if ZIPS_FILE.exists() else {}
    out_dir = pathlib.Path(out) / "data"
    out_dir.mkdir(parents=True, exist_ok=True)
    slugs = {s["code"]: s["slug"] for s in states}
    (out_dir / "zips.json").write_text(json.dumps({z: [v[0], v[1], v[2], slugs.get(v[2], "")] for z, v in zips.items()},
                                                  separators=(",", ":")), encoding="utf-8")
    (out_dir / "career-fairs.json").write_text(json.dumps(
        {"updated": latest, "fairs": [{k: f[k] for k in ("name", "date", "end_date", "time", "format", "audience", "venue",
                                                          "city", "state", "lat", "lon", "url")} for f in fairs]},
        ensure_ascii=False, separators=(",", ":")), encoding="utf-8")

    counts = {s["code"]: sum(1 for f in fairs if f["state"] == s["code"] and f["format"] != "Virtual") for s in states}
    state_grid = "\n".join(
        f'      <a class="state-link" href="/career-fairs/{s["slug"]}">{esc(s["name"])}'
        + (f' <span>{counts[s["code"]]}</span>' if counts[s["code"]] else "") + "</a>"
        for s in states)

    # ---- /career-fairs ----
    soon = [f for f in fairs if f["format"] != "Virtual"][:12]
    soon_html = ("\n".join(fair_card(f) for f in soon) if soon else
                 '      <p class="center">Our first listings are being added now. Check your state page for official help in the meantime, or add your event below.</p>')
    body = f"""<section class="hero page-hero">
  <div class="container center">
    <span class="pill">Updated Every Week · All 50 States</span>
    <h1>Job Fairs &amp; Career Fairs <em>Near You</em></h1>
    <p class="lead" style="margin:0 auto">Upcoming in-person and virtual career fairs across the U.S., checked against each organizer's own page. Search by ZIP code or pick your state.</p>
  </div>
</section>
<section>
  <div class="container">
    {zip_search()}
    <div id="fair-results" aria-live="polite" style="margin-top:32px"></div>
  </div>
</section>
<section class="tint">
  <div class="container">
    <div class="section-head center"><span class="eyebrow">Coming Up</span><h2>The Next Career Fairs on Our List</h2></div>
    <div class="grid g3">
{soon_html}
    </div>
  </div>
</section>
<section>
  <div class="container">
    <div class="section-head center"><span class="eyebrow">By State</span><h2>Career Fairs and Free Job Help in Your State</h2>
      <p class="lead">Every state page lists its upcoming fairs plus the state's own job board, unemployment office and free job centers.</p></div>
    <div class="state-grid">
{state_grid}
    </div>
  </div>
</section>
{PREP}
{SUBMIT}
<section><div class="container narrow"><p class="small center">Listings link to each organizer, who runs the event. Dates and details can change, so confirm on the event's page before you go. Last updated {esc(nice(latest))}.</p></div></section>
{SEARCH_SCRIPT}
{schema_block([event_schema(f) for f in fairs[:40]])}"""
    write_page("career-fairs.html", {
        "title": "Job Fairs & Career Fairs Near You, Updated Weekly | K3 Professional Services",
        "description": "Find upcoming job fairs and career fairs near you by ZIP code, in all 50 states and online. Checked against each organizer's page and updated every week.",
        "active": "resources", "path": "/career-fairs", "crumb": "Career Fairs"}, body)
    sitemap.append((DOMAIN + "/career-fairs", latest))

    # ---- /career-fairs/<state> ----
    for s in states:
        mine = [f for f in fairs if f["state"] == s["code"] and f["format"] != "Virtual"]
        listed = ("\n".join(fair_card(f) for f in mine) if mine else
                  f'      <p>No {esc(s["name"])} fairs on our list yet. New ones are added every week. In the meantime, your state\'s job centers below run free hiring events, and the virtual fairs further down are open to anyone.</p>')
        online = ("\n".join(fair_card(f) for f in virtual[:6]) if virtual else "")
        body = f"""<section class="hero page-hero">
  <div class="container center">
    <span class="pill">{len(mine)} upcoming · Updated weekly</span>
    <h1>Job Fairs &amp; Career Fairs in <em>{esc(s["name"])}</em></h1>
    <p class="lead" style="margin:0 auto">Upcoming career fairs and hiring events in {esc(s["name"])}, plus the state's own free job help. Search by ZIP to see what's closest to you.</p>
  </div>
</section>
<section>
  <div class="container">
    {zip_search(compact=True)}
    <div id="fair-results" aria-live="polite" style="margin-top:32px"></div>
    <div class="section-head center" style="margin-top:24px"><h2>Upcoming {esc(s["name"])} Career Fairs</h2></div>
    <div class="grid g3">
{listed}
    </div>
  </div>
</section>
{f'''<section class="tint"><div class="container"><div class="section-head center"><h2>Virtual Career Fairs Open to {esc(s["name"])} Job Seekers</h2></div><div class="grid g3">
{online}
</div></div></section>''' if online else ""}
<section>
  <div class="container">
    <div class="section-head center"><span class="eyebrow">Free Help From {esc(s["name"])}</span><h2>Official Job Resources</h2></div>
    <div class="grid g3">
      <a class="card" href="{esc(s["jobBank"])}" rel="noopener" target="_blank"><h3>State Job Board</h3><p>{esc(s["name"])}'s own free job bank, with employers you won't always find on the big job sites.</p></a>
      <a class="card" href="{esc(s["workforce"])}" rel="noopener" target="_blank"><h3>American Job Centers</h3><p>Free career counseling, training money and local hiring events. Enter your ZIP for the nearest center.</p></a>
      <a class="card" href="{esc(s["unemployment"])}" rel="noopener" target="_blank"><h3>Unemployment Benefits</h3><p>Where and how to file a claim in {esc(s["name"])}, from the U.S. Department of Labor.</p></a>
    </div>
    <p class="small center" style="margin-top:18px">Links checked {esc(nice(checked)) if checked else "recently"}. <a href="/career-fairs">All states</a> · <a href="/resources">Resource Center</a></p>
  </div>
</section>
{PREP}
{SEARCH_SCRIPT}
{schema_block([event_schema(f) for f in mine])}"""
        meta = {"title": f"{s['name']} Job Fairs & Career Fairs (Updated Weekly) | K3 Professional Services",
                "description": f"Upcoming job fairs and career fairs in {s['name']}, plus the state's free job board, job centers and unemployment help. Search by ZIP code.",
                "active": "resources", "path": f"/career-fairs/{s['slug']}", "crumb": f"{s['name']} Career Fairs"}
        # A state with nothing listed yet stays out of search results, so Google
        # never sees fifty near-identical pages; it joins once a fair is listed.
        if not mine:
            meta["noindex"] = True
        write_page(f"career-fairs/{s['slug']}.html", meta, body)
        if mine:
            sitemap.append((DOMAIN + meta["path"], max([f["checked"] for f in mine if f["checked"]] + [built])))

    # ---- /resources ----
    body = f"""<section class="hero page-hero">
  <div class="container center">
    <span class="pill">Free · For Every Job Seeker</span>
    <h1>The K3 <em>Resource Center</em></h1>
    <p class="lead" style="margin:0 auto">Career fairs near you, your state's free job help, and the tools and guides we use with our own clients. All free.</p>
  </div>
</section>
<section>
  <div class="container">
    <div class="grid g3">
      <a class="card feature" href="/career-fairs"><span class="tag">Updated weekly</span><h3>Job &amp; Career Fairs</h3><p>Search upcoming fairs by ZIP code, in all 50 states and online.</p></a>
      <a class="card feature" href="{{{{ATS}}}}"><span class="tag">Free tool</span><h3>Score Your Resume</h3><p>See how employers' screening software reads your resume, and what to fix first.</p></a>
      <a class="card feature" href="{{{{ASSESS}}}}"><span class="tag">Free tool</span><h3>Career Assessment</h3><p>64 questions, about 15 minutes: the career directions that fit your skills and style.</p></a>
      <a class="card feature" href="/remote-careers"><span class="tag">Daily listings</span><h3>Job Hub</h3><p>Remote, hybrid and onsite openings gathered every morning.</p></a>
      <a class="card feature" href="/certifications"><span class="tag">Guide</span><h3>Certifications &amp; Courses</h3><p>Credentials worth having in today's market, and who issues them.</p></a>
      <a class="card feature" href="/blog"><span class="tag">Guides</span><h3>Career Advice Blog</h3><p>Resumes, interviews, promotions and planning, from people who have done the hiring.</p></a>
    </div>
  </div>
</section>
<section class="tint" id="states">
  <div class="container">
    <div class="section-head center"><span class="eyebrow">By State</span><h2>Free Job Help in Your State</h2>
      <p class="lead">Your state's job board, job centers and unemployment office, with its upcoming career fairs.</p></div>
    <div class="state-grid">
{state_grid}
    </div>
  </div>
</section>
{PREP}"""
    write_page("resources.html", {
        "title": "Free Career Resource Center: Job Fairs, State Job Help & Tools | K3 Professional Services",
        "description": "Free career resources: job and career fairs by ZIP code, every state's job board and job centers, a free resume score and career assessment.",
        "active": "resources", "path": "/resources", "crumb": "Resource Center"}, body)
    sitemap.append((DOMAIN + "/resources", latest))
    print(len(fairs), "upcoming career fairs,", sum(1 for c in counts.values() if c), "states with fairs")
