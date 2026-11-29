"""Derive the English 5-step dashboard (web/template_en.html) from web/template.html."""
import re
from pathlib import Path
src = Path(__file__).with_name("template.html").read_text()
s = src
def rep(a, b, count=1):
    global s
    assert a in s, ("MISSING", a[:80])
    s = s.replace(a, b, count)

# ---- structure: 5 steps, no ground phases
a = s.index("function sarView(){"); b = s.index("const VIEWS=")
s = s[:a] + s[b:]
rep("const VIEWS=[vNav,vSense,vClass,vLoc,vDown,vVer,vAlert];", "const VIEWS=[vNav,vSense,vClass,vLoc,vDown];")
rep("const JDL=DL.j_dl, JEND=Math.min(M.nt-1,JDL+14), GF=30, NF=JEND+1+GF;", "const JDL=DL.j_dl, JEND=Math.min(M.nt-1,JDL+14), GF=0, NF=JEND+1;")
rep(" {n:'Верифікація',d:'AIS + Sentinel-1 (Copernicus)',f:JEND+1},\n {n:'Сповіщення',d:'Авіація і флот: NOTAM, NAVAREA, API',f:JEND+16},\n", "")
rep("else if(e.key==='ArrowRight'){stop();const p=phaseOf(frame);if(p<6)", "else if(e.key==='ArrowRight'){stop();const p=phaseOf(frame);if(p<STEPS.length-1)")
rep("const VER={verified_ais_sar:'AIS + Sentinel-1',verified_ais:'AIS',partial:'частково',unverified:'не підтверджено'};\n", "")
rep("const VER_S={verified_ais_sar:'AIS + S1',verified_ais:'AIS',partial:'частково',unverified:'ні'};\n", "")
rep("""        <span><svg width="12" height="12"><path d="M6 1 L11 6 L6 11 L1 6Z" fill="none" stroke="currentColor"/></svg>детекція Sentinel-1</span>\n""", "")
rep("$('kAlert').textContent=f>=JEND+16?`${Math.round((hms(M.issue_utc)-tAbs(firstDet))/60)} хв`:'—';",
    "$('kAlert').textContent=f>=JDL?`${((tAbs(JDL)-tAbs(firstDet))/60).toFixed(1)} min`:'—';")
rep('<div class="kpi"><b id="kAlert">—</b><span>від сигналу до сповіщення</span></div>', '<div class="kpi"><b id="kAlert">—</b><span>first signal to downlink</span></div>')
rep("""        <div><b>Наземний сегмент</b>Злиття з AIS і Sentinel-1 (Copernicus), розв'язання неоднозначностей, впевненість.</div>
        <div><b>Сповіщення</b>Чернетки NOTAM/NAVAREA для ANSP і морських служб, API для авіакомпаній і судноплавства.</div>""",
    """        <div><b>Next: ground segment</b>AWS Ground Station, decryption, fusion with AIS and Sentinel-1, alerts. Shown separately.</div>""")
# catalog without verification columns
rep("<th>Нав'язана позиція</th><th>Верифікація</th><th>Впевненість</th>", "<th>Induced position</th><th>Confidence (onboard)</th>")
rep("<td>${VER[t.verify.status]}</td><td class=\"n\">${(t.conf_final*100).toFixed(0)}%</td>", "<td class=\"n\">${(t.conf*100).toFixed(0)}%</td>")

# ---- translations
T = [
 ('<html lang="uk">', '<html lang="en">'),
 ("<title>Falco Wings — демо</title>", "<title>Falco Wings — demo</title>"),
 ("<h1>Falco Wings: супутник, що бачить GNSS-спуфінг знизу</h1>", "<h1>Falco Wings: a satellite that sees GNSS spoofing from below</h1>"),
 ('<span>джерел виявлено</span>', '<span>sources detected</span>'),
 ('<span>похибка, 95%</span>', '<span>error, 95%</span>'),
 ('aria-label="Етапи"', 'aria-label="Steps"'),
 ('aria-pressed="false">Справжні позиції</button>', 'aria-pressed="false">Ground truth</button>'),
 ('aria-label="Карта з прольотом супутника"', 'aria-label="Map with the satellite pass"'),
 ('</svg>траса FW-1</span>', '</svg>FW-1 ground track</span>'),
 ('</span>зона прослуховування (ел. ≥ 10°)</span>', '</span>listening zone (el. ≥ 10°)</span>'),
 ('</span>джерело підробки</span>', '</span>spoofing source</span>'),
 ('</span>судно (AIS)</span>', '</span>vessel (AIS)</span>'),
 ('</span>підроблена позиція AIS</span>', '</span>spoofed AIS position</span>'),
 ('aria-label="Відтворення">▶ Пуск</button>', 'aria-label="Play">▶ Play</button>'),
 ('<span class="t" id="tRel">T−300 с</span>', '<span class="t" id="tRel">T−300 s</span>'),
 ('aria-label="Час прольоту"', 'aria-label="Pass time"'),
 ('checked> пауза на кожному етапі</label>', 'checked> pause at each step</label>'),
 ('<label>швидкість <select', '<label>speed <select'),
 ('<h2>Каталог виявлених джерел</h2>', '<h2>Catalogue of detected sources</h2>'),
 ("Квадрат — MGRS; розмір залежить від похибки (1 км при похибці до 1 км, 10 км до 10 км). Нав'язана позиція — те, що бачать жертви спуфінгу.",
  "Square: MGRS, sized by the error (1 km for errors up to 1 km, 10 km up to 10 km). Induced position: where spoofing victims see themselves."),
 ("<h2>Від одного супутника до сузір'я</h2>", "<h2>From one satellite to a constellation</h2>"),
 ("Середній і найдовший інтервал між прольотами над акваторією (кут місця ≥ 15°), сонячно-синхронні орбіти 550 км, розподіл за місцевим часом. Розрахунок на 72 год.",
  "Mean and longest gap between passes over the sea (elevation ≥ 15°), sun-synchronous orbits at 550 km spread in local time. Computed over 72 h."),
 ("<h2>Як це влаштовано</h2>", "<h2>How it works</h2>"),
 ("<div><b>Зенітна антена</b>Приймач Galileo E1 з OSNMA: довірені позиція і час супутника. Наземний спуфер не може прийти «згори».</div>",
  "<div><b>Zenith antenna</b>Galileo E1 receiver with OSNMA: trusted position and time of the satellite. A ground spoofer cannot arrive “from above”.</div>"),
 ("<div><b>Надирна антена</b>L1/E1, знімки IQ по 20 мс за тригером потужності. Справжні GNSS тут лише слабкі відбиття.</div>",
  "<div><b>Nadir antenna</b>L1/E1, 20 ms IQ snapshots on a power trigger. Genuine GNSS shows up here only as weak reflections.</div>"),
 ("<div><b>Falco OBC</b>ATSAMV71: ознаки, класифікатор, доплерівська локалізація, каталог у eMMC.</div>",
  "<div><b>Falco OBC</b>ATSAMV71: features, classifier, Doppler geolocation, catalogue in eMMC.</div>"),
 ("<div><b>Канал на Землю</b>", "<div><b>Downlink</b>"),
 ("<h2>Що спрощено в демо</h2>", "<h2>What the demo simplifies</h2>"),
 ("<li>Сферична Земля, кругові орбіти; Galileo і GPS — моделі Walker, а не реальні альманахи.</li>", "<li>Spherical Earth, circular orbits; Galileo and GPS are Walker models, not real almanacs.</li>"),
 ("<li>Сигнали — на рівні ознак і бюджету лінії, без IQ. Модулі готові до заміни на gps-sdr-sim / GNSS-SDR.</li>", "<li>Signals are modelled at feature and link-budget level, without IQ. Modules can be swapped for gps-sdr-sim / GNSS-SDR.</li>"),
 ("<li>Джерела, AIS-треки, детекції Sentinel-1 і рейси — синтетичні. Справжні дані підключаються через ті самі інтерфейси.</li>", "<li>Emitters, AIS tracks and flights are synthetic. Real data plugs in through the same interfaces.</li>"),
 ("<li>Класифікатор навчено на синтетичних ознаках (RandomForest) — заглушка для моделі ML-команди.</li>", "<li>The classifier is trained on synthetic features (RandomForest), a placeholder for the ML team's model.</li>"),
 ("'Не вдалося завантажити сценарій.'", "'Could not load the scenario.'"),
 ("const R=M.region||{sea_loc:'над Чорним морем',sar_caption:'',radio_text:'',truth_box:null};", "const R=M.region||{sea_loc:'over the sea',sar_caption:'',radio_text:'',truth_box:null};"),
 ("{const d=M.date.split('-').reverse().join('.');", "{const d=M.date;"),
 ("""$('sub').textContent=`LEO-кубсат із двома антенами. Зенітна веде навігацію за Galileo з OSNMA, надирна шукає підробні GNSS-сигнали із Землі. Один проліт ${R.sea_loc}, від першого сигналу до сповіщення для авіації та флоту. Синтетичний сценарій, ${d}.`+(BOX?` Спуфер стоїть у заданому квадраті ${BOX[2][0].toFixed(3).replace('.',',')}–${BOX[0][0].toFixed(3).replace('.',',')}° пн. ш., ${BOX[0][1].toFixed(3).replace('.',',')}–${BOX[1][1].toFixed(3).replace('.',',')}° сх. д.`:'');""",
  """$('sub').textContent=`LEO CubeSat with two antennas. The zenith antenna navigates with Galileo OSNMA, the nadir antenna looks for fake GNSS signals coming from the ground. One pass ${R.sea_loc}, from the first signal to the downlink of the catalogue. Synthetic scenario, ${d}.`+(BOX?` The spoofer sits in the given square ${BOX[2][0].toFixed(3)}–${BOX[0][0].toFixed(3)}° N, ${BOX[0][1].toFixed(3)}–${BOX[1][1].toFixed(3)}° E.`:'');"""),
 ("R.radio_text||'UHF 9,6 кбіт/с для каталогу (кілобайти), S-діапазон для знімків IQ.'", "R.radio_text||'UHF 9.6 kbit/s for the catalogue (kilobytes), S-band for IQ snapshots.'"),
 ("`Карта ${R.sea_gen||''} з прольотом супутника`", "`Map of the ${R.sea||'sea'} with the satellite pass`"),
 ("const TYPE={spoofing:'спуфінг',meaconing:'ретрансляція (meaconing)',jamming:'глушіння',genuine:'справжній / відбиття'};", "const TYPE={spoofing:'spoofing',meaconing:'meaconing (replay)',jamming:'jamming',genuine:'genuine / reflection'};"),
 ("const TYPE_S={spoofing:'спуфінг',meaconing:'ретрансляція',jamming:'глушіння',genuine:'норма'};", "const TYPE_S={spoofing:'spoofing',meaconing:'meaconing',jamming:'jamming',genuine:'normal'};"),
 (" {n:'Навігація супутника',d:'Зенітна антена, Galileo OSNMA',f:0},", " {n:'Satellite navigation',d:'Zenith antenna, Galileo OSNMA',f:0},"),
 (" {n:'Сигнали знизу',d:'Надирна антена слухає Землю',f:firstDet},", " {n:'Signals from below',d:'Nadir antenna listens to Earth',f:firstDet},"),
 (" {n:'Класифікація на борту',d:'Falco OBC: ознаки + ML',f:firstDet+30},", " {n:'Onboard classification',d:'Falco OBC: features + ML',f:firstDet+30},"),
 (" {n:'Локалізація',d:'Крива доплера → квадрат',f:firstDet+90},", " {n:'Geolocation',d:'Doppler curve → square',f:firstDet+90},"),
 (" {n:'Скидання на Землю',d:DL.gs.short||DL.gs.name,f:JDL},", " {n:'Downlink',d:DL.gs.short||DL.gs.name,f:JDL},"),
 ("c.name!=='Івано-Франківськ'", "c.name!=='Ivano-Frankivsk'"),
 ("${bad?' · підроблена позиція':''}", "${bad?' · spoofed position':''}"),
 ('fill="var(--red2)">заданий квадрат</text>', 'fill="var(--red2)">given square</text>'),
 ('fill="var(--red2)">істина: ${esc(TYPE_S[t.truth.type])}</text>', 'fill="var(--red2)">truth: ${esc(TYPE_S[t.truth.type])}</text>'),
 ("FW-1 за ${dkm} км ${yo>P.H?'на південь':'на північ'}", "FW-1 ${dkm} km to the ${yo>P.H?'south':'north'}"),
 ("$('mapNote').textContent=ground?'наземний сегмент':`супутник: ${f1(sl)}° пн. ш., ${f1(so)}° сх. д., 550 км`;", "$('mapNote').textContent=ground?'ground segment':`satellite: ${LL(sl,so,1)}, 550 km`;"),
 ("<h2>1 · Навігація супутника</h2>", "<h2>1 · Satellite navigation</h2>"),
 ("<p class=\"lead\">Зенітна антена приймає Galileo і GPS згори. Galileo OSNMA криптографічно підтверджує навігаційні повідомлення, тож позиція і час супутника — довірена основа для всіх подальших вимірів.</p>",
  "<p class=\"lead\">The zenith antenna receives Galileo and GPS from above. Galileo OSNMA cryptographically authenticates the navigation messages, so the satellite's own position and time are a trusted base for every measurement.</p>"),
 ('aria-label="Небо над супутником"', 'aria-label="Sky above the satellite"'),
 ('fill="var(--mute)">Пн</text>', 'fill="var(--mute)">N</text>'),
 ("<span>Galileo видно (●)</span>", "<span>Galileo in view (●)</span>"),
 ("<span>GPS видно (○)</span>", "<span>GPS in view (○)</span>"),
 ("<dt>OSNMA, ланцюг TESLA</dt><dd><span class=\"pill ok\">перевірено</span></dd><dt>OSNMA, MACK</dt><dd><span class=\"pill ok\">перевірено</span></dd><dt>Похибка позиції</dt><dd>${f1(z.pos_err_m)} м</dd><dt>Похибка часу</dt><dd>${z.time_err_ns} нс</dd>",
  "<dt>OSNMA, TESLA chain</dt><dd><span class=\"pill ok\">verified</span></dd><dt>OSNMA, MACK</dt><dd><span class=\"pill ok\">verified</span></dd><dt>Position error</dt><dd>${f1(z.pos_err_m)} m</dd><dt>Time error</dt><dd>${z.time_err_ns} ns</dd>"),
 ("<p class=\"note\">Самозахист: сигнал наземного спуфера приходить у задню пелюстку зенітної антени (−25 дБі) і не проходить OSNMA.</p>",
  "<p class=\"note\">Self-protection: a ground spoofer's signal arrives in the back lobe of the zenith antenna (−25 dBi) and fails OSNMA.</p>"),
 ("`ΔN ${f1(dn)} дБ`:`C/N₀ ${f1(c)} дБ·Гц`", "`ΔN ${f1(dn)} dB`:`C/N₀ ${f1(c)} dB-Hz`"),
 ('<span title="надир − зеніт">+${f1(t.features.nadir_minus_zenith_db)} дБ</span>', '<span title="nadir − zenith">+${f1(t.features.nadir_minus_zenith_db)} dB</span>'),
 ("<h2>2 · Сигнали знизу</h2>", "<h2>2 · Signals from below</h2>"),
 ("<p class=\"lead\">Надирна антена дивиться на Землю. Справжній GNSS тут — лише слабкі відбиття. Сильний сигнал, що в надирній антені на ~27 дБ потужніший, ніж у зенітній, іде із Землі.</p>",
  "<p class=\"lead\">The nadir antenna looks at Earth. Genuine GNSS appears here only as weak reflections. A strong signal that is ~27 dB stronger in the nadir antenna than in the zenith one comes from the ground.</p>"),
 ("<h3>Зараз у прийомі</h3>", "<h3>Being received now</h3>"),
 ("'<p class=\"note\">Підозрілих сигналів немає.</p>'", "'<p class=\"note\">No suspicious signals.</p>'"),
 ("<span>відбиття GNSS-R (норма)</span>", "<span>GNSS-R reflections (normal)</span>"),
 ("<span>підозрілих джерел</span>", "<span>suspicious sources</span>"),
 ("<p class=\"note\">Ознаки на знімок: C/N₀, різниця надир − зеніт, відхилення доплера від справжніх супутників (~20 кГц), спільний доплер усіх PRN, OSNMA, підйом шуму.</p>",
  "<p class=\"note\">Features per snapshot: C/N₀, nadir − zenith difference, Doppler offset from the genuine satellites (~20 kHz), common Doppler of all PRNs, OSNMA, noise-floor rise.</p>"),
 ("<span class=\"note\">${n} знімків</span>", "<span class=\"note\">${n} snapshots</span>"),
 ("<th>істина \\\\ прогноз</th>", "<th>truth \\\\ predicted</th>"),
 ("<h2>3 · Класифікація на борту</h2>", "<h2>3 · Onboard classification</h2>"),
 ("<p class=\"lead\">Falco OBC групує знімки за спільним доплером у треки і класифікує кожен знімок. Рішення по треку — більшість голосів. Ретрансляцію від спуфінгу відрізняє OSNMA: повторений справжній сигнал проходить перевірку, згенерований — ні.</p>",
  "<p class=\"lead\">Falco OBC groups snapshots into tracks by their common Doppler and classifies every snapshot. The track decision is a majority vote. OSNMA separates meaconing from spoofing: a replayed genuine signal passes the check, a generated one does not.</p>"),
 ("'<p class=\"note\">Очікування перших знімків…</p>'", "'<p class=\"note\">Waiting for the first snapshots…</p>'"),
 ("<h3>Модель: точність ${(ml.accuracy*100).toFixed(1)}% на тесті</h3>", "<h3>Model: ${(ml.accuracy*100).toFixed(1)}% accuracy on the test set</h3>"),
 (". Найважливіші ознаки: ${", ". Top features: ${"),
 ("${Math.round(x0)} с</text>", "${Math.round(x0)} s</text>"),
 ("+${Math.round(x1)} с від TCA</text>", "+${Math.round(x1)} s from TCA</text>"),
 ('fill="var(--mute)">кГц</text>', 'fill="var(--mute)">kHz</text>'),
 ('aria-label="Крива доплера"', 'aria-label="Doppler curve"'),
 ("'<p class=\"note\">Ще недостатньо вимірів для оцінки.</p>'", "'<p class=\"note\">Not enough measurements for an estimate yet.</p>'"),
 ('fill="var(--ink)">істина</text>', 'fill="var(--ink)">truth</text>'),
 ('fill="var(--ink)">${bar} км</text>', 'fill="var(--ink)">${bar} km</text>'),
 ('aria-label="Збільшення: еліпс похибки і квадрат"', 'aria-label="Zoom: error ellipse and square"'),
 ("<dt>Оцінка</dt><dd>${L.lat.toFixed(4)}° пн. ш., ${L.lon.toFixed(4)}° сх. д.</dd><dt>Похибка 95%</dt><dd>${f2(L.a)} × ${f2(L.b)} км</dd>",
  "<dt>Estimate</dt><dd>${LL(L.lat,L.lon,4)}</dd><dt>Error 95%</dt><dd>${f2(L.a)} × ${f2(L.b)} km</dd>"),
 ("<dt>Квадрат MGRS</dt><dd><b>${esc(t.square.pretty)}</b> (${t.square.size_km} км)</dd>", "<dt>MGRS square</dt><dd><b>${esc(t.square.pretty)}</b> (${t.square.size_km} km)</dd>"),
 ("<dt>Жертви бачать себе</dt><dd>${t.fake_pvt.lat.toFixed(3)}°, ${t.fake_pvt.lon.toFixed(3)}° (${f1(t.fake_pvt.dist_from_source_km)} км від джерела)</dd>",
  "<dt>Victims see themselves at</dt><dd>${t.fake_pvt.lat.toFixed(3)}°, ${t.fake_pvt.lon.toFixed(3)}° (${f1(t.fake_pvt.dist_from_source_km)} km from the source)</dd>"),
 ("<dt>Реальна помилка</dt><dd>${f2(t.truth.err_km)} км</dd>", "<dt>Actual error</dt><dd>${f2(t.truth.err_km)} km</dd>"),
 ("<dt>У заданому квадраті</dt><dd>${t.in_box?'так':'ні'}</dd>", "<dt>Inside the given square</dt><dd>${t.in_box?'yes':'no'}</dd>"),
 ("<span class=\"pill warn\">неоднозначність</span> Крива доплера майже однакова для точки і її дзеркала відносно траси. ${t.alt&&L.final?'Обидва кандидати йдуть на Землю, вибір зробить верифікація.':'Розв\\'язується з накопиченням вимірів (обертання Землі).'}",
  "<span class=\"pill warn\">ambiguity</span> The Doppler curve is almost the same for the point and its mirror across the track. ${t.alt&&L.final?'Both candidates are downlinked; the ground segment picks one.':'Resolves as measurements accumulate (Earth rotation).'}"),
 ("<h2>4 · Локалізація</h2>", "<h2>4 · Geolocation</h2>"),
 ("<p class=\"lead\">Нерухоме джерело на Землі дає характерну S-подібну криву доплера під час прольоту. Підгонка кривої дає координати, похибку і квадрат; оцінка уточнюється з кожним знімком.</p>",
  "<p class=\"lead\">A fixed emitter on the ground produces a characteristic S-shaped Doppler curve during the pass. Fitting the curve gives coordinates, error and a square; the estimate tightens with every snapshot.</p>"),
 ("'<p class=\"note\">Трек ще не почався.</p>'", "'<p class=\"note\">The track has not started yet.</p>'"),
 ("<h2>5 · Скидання на Землю</h2>", "<h2>5 · Downlink</h2>"),
 ("<p class=\"lead\">Після останнього знімка бортова підгонка завершена, каталог іде на наземну станцію (${esc(DL.gs.name)}), щойно вона в зоні видимості.</p>",
  "<p class=\"lead\">After the last snapshot the onboard fit is final, and the catalogue goes down to the ground station (${esc(DL.gs.name)}) as soon as it is in view.</p>"),
 ("<span>кут місця над НС</span>", "<span>elevation at the station</span>"),
 ("<b>${f1(DL.bytes/1000)} КБ</b><span>каталог ${T.length} джерел</span>", "<b>${f1(DL.bytes/1000)} KB</b><span>catalogue, ${T.length} source${T.length>1?'s':''}</span>"),
 ("Math.round(DL.dur_s*1000))+' мс':f1(DL.dur_s)+' с'", "Math.round(DL.dur_s*1000))+' ms':f1(DL.dur_s)+' s'"),
 ("f1(DL.rate_bps/1e6)+' Мбіт/с (оцінка)':f1(DL.rate_bps/1000)+' кбіт/с'", "f1(DL.rate_bps/1e6)+' Mbit/s (estimate)':f1(DL.rate_bps/1000)+' kbit/s'"),
 ("'<div class=\"mini\"><b>0 МБ</b><span>сирі IQ лишаються на борту (MVP)</span></div>'", "'<div class=\"mini\"><b>0 MB</b><span>raw IQ stays on board (MVP)</span></div>'"),
 ("<b>${f1(DL.iq_bytes/1e6)} МБ</b><span>знімки IQ, S-діапазон, ${(DL.iq_bytes*8/DL.iq_rate_bps).toFixed(0)} с</span>", "<b>${f1(DL.iq_bytes/1e6)} MB</b><span>IQ snapshots, S-band, ${(DL.iq_bytes*8/DL.iq_rate_bps).toFixed(0)} s</span>"),
 ("<h3>Пакет</h3>", "<h3>Packet</h3>"),
 ("${t.alt?'2 кандидати':esc(t.square.pretty)}", "${t.alt?'2 candidates':esc(t.square.pretty)}"),
 ("<p class=\"note\">Перший сигнал о ${fmt(tAbs(firstDet))}, каталог на Землі о ${fmt(tAbs(JDL))} UTC.</p>", "<p class=\"note\">First signal at ${fmt(tAbs(firstDet))}, catalogue on the ground at ${fmt(tAbs(JDL))} UTC.</p>"),
 ("`${f2(fin[Math.floor(fin.length/2)])} км`", "`${f2(fin[Math.floor(fin.length/2)])} km`"),
 ("rel===null?'наземний сегмент':`T${rel<0?'−':'+'}${Math.abs(Math.round(rel))} с`", "rel===null?'ground segment':`T${rel<0?'−':'+'}${Math.abs(Math.round(rel))} s`"),
 ("<th>Джерело</th><th>Тип</th><th>Квадрат MGRS</th><th>Координати</th><th>Похибка 95%</th><th>Сигнали</th>", "<th>Source</th><th>Type</th><th>MGRS square</th><th>Coordinates</th><th>Error 95%</th><th>Signals</th>"),
 ("${truth?'<th>Реальна помилка</th>':''}${truth&&BOX?'<th>У заданому квадраті</th>':''}", "${truth?'<th>Actual error</th>':''}${truth&&BOX?'<th>Inside given square</th>':''}"),
 ("${f2(t.est.a95_km)} км</td>", "${f2(t.est.a95_km)} km</td>"),
 ("'смуга L1/E1'", "'L1/E1 band'"),
 ("{fail:'не пройдено',pass:'пройдено',\"n/a\":'—'}", "{fail:'failed',pass:'passed',\"n/a\":'—'}"),
 ("${f2(t.truth.err_km)} км</td>`:''}${truth&&BOX?`<td>${t.in_box?'так':'ні'}</td>`:''}", "${f2(t.truth.err_km)} km</td>`:''}${truth&&BOX?`<td>${t.in_box?'yes':'no'}</td>`:''}"),
 ("${c.n===1?'супутник':c.n<5?'супутники':'супутників'}", "${c.n===1?'satellite':'satellites'}"),
 ('title="середній / найдовший інтервал"', 'title="mean / longest gap"'),
 ("Math.round(c.mean_revisit_min)+' хв':(c.mean_revisit_min/60).toFixed(1)+' год'", "Math.round(c.mean_revisit_min)+' min':(c.mean_revisit_min/60).toFixed(1)+' h'"),
 ("`<p class=\"note\">Смуга — середній інтервал, червона риска — найдовший. ${C[C.length-1].n} супутників: ${C[C.length-1].passes_per_day} прольоти на добу, найдовша пауза ${Math.round(C[C.length-1].max_gap_min)} хв.</p>`",
  "`<p class=\"note\">Bar: mean gap; red tick: longest gap. ${C[C.length-1].n} satellites: ${C[C.length-1].passes_per_day} passes per day, longest gap ${Math.round(C[C.length-1].max_gap_min)} min.</p>`"),
 ("$('play').textContent='❚❚ Пауза'", "$('play').textContent='❚❚ Pause'"),
 ("$('play').textContent='▶ Пуск'", "$('play').textContent='▶ Play'"),
 ("cp.textContent='Скопійовано'},()=>{cp.textContent='Не вдалося'}", "cp.textContent='Copied'},()=>{cp.textContent='Failed'}"),
]
for a, b in T:
    rep(a, b, s.count(a) if a in s else 1)
# English number format (no decimal comma) + hemisphere-aware coordinates
rep("const f1=v=>Number(v).toFixed(1).replace('.',','), f2=v=>Number(v).toFixed(2).replace('.',',');", "const f1=v=>Number(v).toFixed(1), f2=v=>Number(v).toFixed(2);\nconst LL=(la,lo,d)=>`${Math.abs(la).toFixed(d)}° ${la<0?'S':'N'}, ${Math.abs(lo).toFixed(d)}° ${lo<0?'W':'E'}`;")

# ---- AWS console look (aws-cloud/site/style.css): flat, dense, dark, IBM Plex
rep('<link href="https://fonts.googleapis.com/css2?family=Inter+Tight:wght@500;600;700&family=Inter:wght@400;500;600&display=swap" rel="stylesheet">',
    '<link href="https://fonts.googleapis.com/css2?family=IBM+Plex+Sans:wght@400;500;600&family=IBM+Plex+Mono:wght@400;500&display=swap" rel="stylesheet">')
AWS_CSS = """
/* AWS ground-segment console look: flat, dense, dark; IBM Plex Sans/Mono; spoofing magenta, jamming amber, accent blue */
:root,:root[data-theme=light],:root[data-theme=dark]{color-scheme:dark;
 --bg:#0d1117;--panel:#11161e;--panel2:#161c26;--ink:#d7dee8;--mute:#8a96a8;--dim:#5d6878;--line:#232c39;--line2:#2f3a4a;
 --red:#c46fd6;--red2:#d9a3e3;--alarm:#e0525e;--acc:#4ea1d3;--amber:#d9a13b;--teal:#3fb39f;--green:#4cae6e;
 --sea:#0b0f14;--land:#1a212b;--border:#2f3a4a;--grid:rgba(255,255,255,.035);--sat:#d7dee8;--ais:#3fb39f}
body{font:13.5px/1.45 "IBM Plex Sans",system-ui,sans-serif}
h1,h2,h3{font-family:"IBM Plex Sans",system-ui,sans-serif}
.wrap{max-width:1720px}
.card{border-radius:3px;border:1px solid var(--line)}
.top{border-bottom:1px solid var(--line);margin-bottom:12px;padding:2px 2px 12px}
.brand h1{font-size:15px;font-weight:600;letter-spacing:.12em;text-transform:uppercase}
.brand h1 span{letter-spacing:0;text-transform:none;font-weight:400;color:var(--mute);margin-left:12px;font-size:13px}
.brand p{font-size:12.5px;margin-top:6px;max-width:100ch}
.kpi{border:1px solid var(--line);border-radius:3px}
.kpi b,.kpi.clock b{font:500 21px/1.2 "IBM Plex Mono",monospace}
.kpi span{font-size:11.5px}
.flow-h{font:500 11px "IBM Plex Mono",monospace;letter-spacing:.08em;color:var(--mute);padding:4px 8px 8px;border-bottom:1px solid var(--line);margin-bottom:2px}
.flow-next{font-size:11.5px;color:var(--dim);padding:10px 8px 4px;border-top:1px solid var(--line);margin-top:4px;line-height:1.5}
.flow-next b{color:var(--mute);font-weight:500}
.step{border-radius:3px;padding:8px}
.step i{border-radius:2px;width:20px;height:20px;font:500 11px "IBM Plex Mono",monospace;border:1px solid var(--line2)}
.step b{font-size:11.5px;text-transform:uppercase;letter-spacing:.05em;font-weight:600}
.step small{font-size:11.5px}
.step.done i{background:none;border-color:var(--green);color:var(--green)}
.step.now{background:var(--panel2)}
.step.now i{border-color:var(--amber);color:var(--amber);box-shadow:none}
.step.sel{outline:1px solid var(--line2)}
.panel h2{font-size:12px;text-transform:uppercase;letter-spacing:.05em;font-weight:600}
.panel h3{font-size:11px;text-transform:uppercase;letter-spacing:.05em;color:var(--mute);font-weight:600}
.lead{font-size:12.5px}
.below .card h2{font-size:12px;text-transform:uppercase;letter-spacing:.05em}
.mini{border-radius:3px;background:var(--bg);border:1px solid var(--line)}
.mini b{font:500 18px/1.25 "IBM Plex Mono",monospace}
.mini span{font-size:11.5px}
.kv dd,td.n,.t,.row .id,.scrub .mk,.timeline .t{font-family:"IBM Plex Mono",monospace}
.kv{font-size:12px}
.row{background:var(--bg);border:1px solid var(--line);border-radius:3px;font-size:12px}
.pill{background:none!important;border:1px solid currentColor;border-radius:2px;font:500 11px "IBM Plex Mono",monospace;padding:0 5px}
.pill.spoofing,.pill.meaconing{color:var(--red)}.pill.jamming{color:var(--amber)}.pill.genuine{color:var(--mute)}.pill.ok{color:var(--green)}.pill.warn{color:var(--amber)}
.bar{background:var(--line2);height:4px}.bar>div{background:var(--acc)}.bar.r>div{background:var(--red)}
.chip{border-radius:3px;font:500 12px "IBM Plex Sans",sans-serif;min-height:30px;padding:4px 10px;background:var(--panel2);border-color:var(--line2)}
.chip[aria-pressed=true]{background:var(--panel2);color:var(--ink);border-color:var(--acc);box-shadow:inset 0 -2px 0 var(--acc)}
.tab{border-radius:3px;font:500 12px "IBM Plex Mono",monospace;min-height:28px}
.tab[aria-selected=true]{background:var(--panel2);color:var(--ink);border-color:var(--acc);box-shadow:inset 0 -2px 0 var(--acc)}
.btn{border-radius:3px;background:var(--panel2);border-color:var(--line2);font:500 12px "IBM Plex Sans",sans-serif;min-height:32px}
.btn.primary{background:var(--panel2);border-color:var(--acc);color:var(--ink);font-weight:500}
.btn:hover,.chip:hover{border-color:var(--acc)}
.step:focus-visible,.btn:focus-visible,.chip:focus-visible,.tab:focus-visible{outline-color:var(--acc)}
.scrub .trk{height:2px;top:21px;background:var(--line2)}.scrub .fill{height:2px;top:21px;background:var(--acc)}
.scrub .knob{width:10px;height:14px;border-radius:1px;margin-left:-5px;top:15px;background:var(--acc);box-shadow:none}
.scrub .tick{background:var(--line2)}
pre{background:var(--bg);border:1px solid var(--line);border-radius:3px;font:11.5px/1.55 "IBM Plex Mono",monospace;color:var(--mute)}
th{color:var(--mute);font-size:11px;text-transform:uppercase;letter-spacing:.04em;font-weight:600}
td,th{border-color:var(--line)}
table{font-size:12.5px}
.cb .b{background:var(--bg)}.cb .b>div{background:var(--acc)}.cb .b>em{border-color:var(--alarm)}
.arch div{background:var(--bg);border:1px solid var(--line);border-radius:3px;font-size:12.5px}
.arch b{font-family:"IBM Plex Sans",sans-serif;font-size:11.5px;text-transform:uppercase;letter-spacing:.05em}
.legend{font-size:12px}
select{background:var(--bg);color:var(--ink);border:1px solid var(--line2);border-radius:3px;font:12px "IBM Plex Sans",sans-serif}
ul.plain{font-size:13px}
"""
i = s.index("</style>")
s = s[:i] + AWS_CSS + s[i:]
rep("<h1>Falco Wings: a satellite that sees GNSS spoofing from below</h1>", "<h1>Falco Wings<span>Onboard GNSS spoofing detection · FW-1, steps 1–5 on board</span></h1>")
rep("""  $('flow').innerHTML=STEPS.map(""", """  $('flow').innerHTML='<div class="flow-h">ON BOARD · FW-1</div>'+STEPS.map(""")
rep("""<small>${s.d}</small></span></button>`).join('');""", """<small>${s.d}</small></span></button>`).join('')+'<div class="flow-next"><b>Then on the ground (AWS console):</b><br>1 Falco event · 2 AIS history · 3 Sentinel-1</div>';""")
for k in range(1, 6):
    rep(f"<h2>{k} · ", f"<h2>On board {k} · ")
# map colours
rep("""fill="${bad?'var(--red)':'var(--ink)'}" opacity="${bad?1:.75}">""", """fill="${bad?'var(--red)':'var(--ais)'}" opacity="${bad?1:.8}">""")
rep("""fill="color-mix(in srgb,var(--sat) 5%,transparent)" stroke="var(--sat)" stroke-width="1" """, """fill="color-mix(in srgb,var(--acc) 5%,transparent)" stroke="var(--acc)" stroke-width="1" """)
rep("""fill="none" stroke="var(--sat)" stroke-width="2.2"/>""", """fill="none" stroke="var(--acc)" stroke-width="2"/>""")
rep("""fill="none" stroke="var(--sat)" stroke-width="1.2" stroke-dasharray="4 4" opacity=".55"/>""", """fill="none" stroke="var(--acc)" stroke-width="1.2" stroke-dasharray="4 4" opacity=".55"/>""")
rep("""stroke="var(--red)" stroke-width="2" stroke-dasharray="6 4"><animate""", """stroke="var(--acc)" stroke-width="2" stroke-dasharray="6 4"><animate""")
rep("""fill="none" stroke="var(--red)" stroke-width="2"/><text x="${(X(BOX[1][1])+8).toFixed(1)}" y="${(Y(BOX[1][0])-6).toFixed(1)}" font-size="11" fill="var(--red2)">given square</text>""",
    """fill="none" stroke="var(--alarm)" stroke-width="2"/><text x="${(X(BOX[1][1])+8).toFixed(1)}" y="${(Y(BOX[1][0])-6).toFixed(1)}" font-size="11" fill="var(--alarm)">given square</text>""")
rep("""<circle r="9" fill="none" stroke="var(--red)" stroke-width="1.4" stroke-dasharray="2 2"/><text x="11" y="13" font-size="10.5" fill="var(--red2)">truth:""",
    """<circle r="9" fill="none" stroke="var(--alarm)" stroke-width="1.4" stroke-dasharray="2 2"/><text x="11" y="13" font-size="10.5" fill="var(--alarm)">truth:""")
rep("""fill="none" stroke="var(--red)" stroke-width="1.6" stroke-dasharray="5 3"/>`;""", """fill="none" stroke="var(--alarm)" stroke-width="1.6" stroke-dasharray="5 3"/>`;""")
rep("""<span><span class="sw" style="background:var(--ink);width:7px;height:7px"></span>vessel (AIS)</span>""", """<span><span class="sw" style="background:var(--ais);width:7px;height:7px"></span>vessel (AIS)</span>""")
rep("""<line x1="1" y1="5" x2="21" y2="5" stroke="currentColor" stroke-width="2"/></svg>FW-1 ground track""", """<line x1="1" y1="5" x2="21" y2="5" stroke="var(--acc)" stroke-width="2"/></svg>FW-1 ground track""")
# step 5: the Falco event packet the AWS console ingests
a = s.index("function vDown(f){"); b = s.index("const VIEWS=")
s = s[:a] + r"""function vDown(f){
  const j=Math.min(f,JEND),P=D.falco_packet;
  const pk=P?`<h3>Falco event · CCSDS Space Packet, APID ${esc(P.apid)}</h3>
  <dl class="kv"><dt>Flags</dt><dd>spoofing detected = ${P.flags_spoofing}</dd>
  <dt>Area box</dt><dd>${P.box[0].toFixed(6)}–${P.box[2].toFixed(6)}° E<br>${P.box[1].toFixed(6)}–${P.box[3].toFixed(6)}° N</dd>
  <dt>Satellites</dt><dd>${P.sats.map(x=>esc(x.prn)).join(' ')} · E1 · ${P.sats[0].conf}%</dd>
  <dt>Size, CRC</dt><dd>${P.size} B · ${esc(P.crc)}</dd></dl>
  <pre style="white-space:pre-wrap">${esc(P.hex)}</pre>
  <p class="note">Format of aws-cloud/ground-bridge/SCHEMA.md, decodes with falco_ccsds.py. The area box is a 20 km search area centred on the Doppler fit (${D.tracks[0].est.lat.toFixed(4)}° N, ${D.tracks[0].est.lon.toFixed(4)}° E).</p>`:'';
  return `<h2>On board 5 · Downlink</h2>
  <p class="lead">After the last snapshot the onboard fit is final. The event goes down through ${esc(DL.gs.name)} and enters the ground pipeline on IoT Core topic falco/events, step 1 of the AWS console.</p>
  <div class="grid2"><div class="mini"><b>${f1(DL.gs_el[j])}°</b><span>elevation at the station</span></div><div class="mini"><b>${P?P.size+' B':f1(DL.bytes/1000)+' KB'}</b><span>${P?'Falco event packet':'catalogue'}</span></div>
  <div class="mini"><b>S-band</b><span>CCSDS + SDLS link</span></div><div class="mini"><b>0 MB</b><span>raw IQ stays on board (MVP)</span></div></div>
  ${pk}
  <p class="note">First signal at ${fmt(tAbs(firstDet))}, event on the ground at ${fmt(tAbs(JDL))} UTC.</p>`;
}
""" + s[b:]
rep("""Synthetic scenario, ${d}.`""", """Synthetic scenario, ${d}.`+(M.date==='2026-11-09'?' Same event as the AWS ground-segment console: North Sea north of Texel, Falco event around 17:15 UTC.':'')""")

left = [l for l in s.split("\n") if re.search("[А-Яа-яІіЇїЄєҐґ]", l)]
print("cyrillic lines left:", len(left))
for l in left: print("  ", l[:160])
Path(__file__).with_name("template_en.html").write_text(s)
