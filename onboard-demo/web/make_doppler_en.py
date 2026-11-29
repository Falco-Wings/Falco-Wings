"""Derive the English Doppler explainer (web/doppler_template_en.html)."""
import re
from pathlib import Path
s = Path(__file__).with_name("doppler_template.html").read_text()
T = [
 ('<html lang="uk">', '<html lang="en">'),
 ("<title>Falco Wings — доплер</title>", "<title>Falco Wings — Doppler</title>"),
 ("<h1>Спуфер видає себе доплером</h1>", "<h1>A spoofer gives itself away by its Doppler</h1>"),
 ("<p>Супутник летить на висоті 550 км зі швидкістю ~7,6 км/с, тому кожен прийнятий сигнал зміщений за частотою. Для справжніх сигналів Galileo і GPS це зміщення можна точно передбачити: ми знаємо свою орбіту (OSNMA) і орбіти навігаційних супутників. Сигнал спуфера приходить із нерухомої точки на Землі, і його доплер видає це одразу.</p>",
  "<p>The satellite flies at 550 km and ~7.6 km/s, so every received signal is shifted in frequency. For genuine Galileo and GPS signals that shift can be predicted exactly: we know our own orbit (OSNMA) and the orbits of the navigation satellites. A spoofer's signal comes from a fixed point on the ground, and its Doppler shows that at once.</p>"),
 ('<p class="mute" style="font-size:14.5px">Трек <span id="trkid"></span> із демо: <span id="trkname"></span>, проліт FW-1 о <span id="tca"></span> UTC, частота L1/E1 1575,42 МГц.</p>',
  '<p class="mute" style="font-size:14.5px">Track <span id="trkid"></span> from the demo: <span id="trkname"></span>, FW-1 pass at <span id="tca"></span> UTC, L1/E1 1575.42 MHz.</p>'),
 ('aria-label="Схема: справжні сигнали згори, підробка знизу"', 'aria-label="Diagram: genuine signals from above, spoofed signal from below"'),
 ('<button class="btn primary" id="play">▶ Пуск</button>', '<button class="btn primary" id="play">▶ Play</button>'),
 ('<span class="t" id="tNow">T−000 с</span>', '<span class="t" id="tNow">T−000 s</span>'),
 ('aria-label="Час прольоту"', 'aria-label="Pass time"'),
 ("<h2>Справжні Galileo і спуфер на одному графіку</h2>", "<h2>Genuine Galileo and the spoofer on one chart</h2>"),
 ('aria-label="Доплер справжніх супутників Galileo і сигналів спуфера в часі"', 'aria-label="Doppler of genuine Galileo satellites and spoofed signals over time"'),
 ("</svg>справжній Galileo, зенітна антена</span>", "</svg>genuine Galileo, zenith antenna</span>"),
 ("</svg>прогноз наперед</span>", "</svg>prediction ahead</span>"),
 ("</svg>ті самі PRN від спуфера, надирна антена</span>", "</svg>same PRNs from the spoofer, nadir antenna</span>"),
 ("<p><b>Справжні</b> лінії розкидані і пологі: кожен супутник Galileo в іншому напрямку, за 23 тис. км, тож доплер змінюється повільно і його можна передбачити наперед.</p>",
  "<p><b>Genuine</b> lines are spread out and gentle: each Galileo satellite is in a different direction, 23,000 km away, so its Doppler changes slowly and can be predicted ahead.</p>"),
 ("<p><b>Спуфер</b> дає пучок: усі PRN разом, різкий перехід через нуль. Так поводиться одне нерухоме джерело за кілька сотень кілометрів.</p>",
  "<p>The <b>spoofer</b> makes a bundle: all PRNs together, a sharp zero crossing. That is how a single fixed emitter a few hundred kilometres away behaves.</p>"),
 ('<span id="r0gl">справжній, зеніт</span>', '<span id="r0gl">genuine, zenith</span>'),
 ('<span id="r0sl">спуфер, надир</span>', '<span id="r0sl">spoofer, nadir</span>'),
 ("<span>різниця для того самого PRN</span>", "<span>difference for the same PRN</span>"),
 ("<h2>Тест 1: доплер підробки не збігається з орбітами</h2>", "<h2>Test 1: the spoofed Doppler does not match the orbits</h2>"),
 ('aria-label="Доплер по кожному PRN: прогноз і виміри"', 'aria-label="Doppler per PRN: prediction and measurements"'),
 ("</svg>прогноз з орбіт і ефемерид</span>", "</svg>prediction from orbits and ephemerides</span>"),
 ("</svg>зенітна антена (справжній)</span>", "</svg>zenith antenna (genuine)</span>"),
 ("</svg>надирна антена (знизу)</span>", "</svg>nadir antenna (from below)</span>"),
 ("<p>Для кожного PRN бортовий комп'ютер рахує, який доплер мав би справжній сигнал саме в цій точці орбіти. Зенітна антена збігається з прогнозом до герц. Сигнал із надирної антени промахується на кілогерци.</p>",
  "<p>For every PRN the onboard computer predicts the Doppler a genuine signal must have at this exact point of the orbit. The zenith antenna matches the prediction to within hertz. The nadir signal misses by kilohertz.</p>"),
 ("<span>зеніт: відхилення, медіана</span>", "<span>zenith: offset, median</span>"),
 ("<span>надир: відхилення, медіана</span>", "<span>nadir: offset, median</span>"),
 ('<p>Поріг: <b>200 Гц</b>. Рішення: <span class="verdict" id="v1">—</span></p>', '<p>Threshold: <b>200 Hz</b>. Decision: <span class="verdict" id="v1">—</span></p>'),
 ("<h2>Тест 2: усі PRN підробки зсунуті однаково</h2>", "<h2>Test 2: all spoofed PRNs shift together</h2>"),
 ('aria-pressed="true">Сирі виміри</button>', 'aria-pressed="true">Raw measurements</button>'),
 ('aria-pressed="false">Після вирахування «наземного» доплера</button>', 'aria-pressed="false">After removing the “ground” Doppler</button>'),
 ('aria-label="Доплер усіх PRN у часі"', 'aria-label="Doppler of all PRNs over time"'),
 ("<p>Справжні сигнали летять від різних супутників і мають різний доплер. Спуфер передає всі PRN з однієї антени, тож рух супутника додає до них <b>один і той самий</b> зсув.</p>",
  "<p>Genuine signals come from different satellites and have different Doppler. A spoofer transmits all PRNs from one antenna, so the satellite's motion adds <b>the same</b> shift to all of them.</p>"),
 ('<p>Віднімаємо той доплер, який спуфер імітує для наземного приймача, і всі <span id="r2n">15</span> ліній злипаються в одну криву. Це доводить: джерело одне.</p>',
  '<p>Remove the Doppler the spoofer emulates for a ground receiver, and all <span id="r2n">15</span> lines collapse into one curve. That proves there is a single source.</p>'),
 ("<span>розкид між PRN зараз</span>", "<span>spread between PRNs now</span>"),
 ("<h2>Форма кривої каже, де стоїть передавач</h2>", "<h2>The shape of the curve says where the emitter is</h2>"),
 ('aria-label="Спільний доплер і гіпотеза положення"', 'aria-label="Common Doppler and a position hypothesis"'),
 ('Гіпотеза: відстань від траси супутника, <b id="d3v"></b>', 'Hypothesis: distance from the ground track, <b id="d3v"></b>'),
 ('<button class="btn" id="b3best">Найкраща підгонка</button><button class="btn" id="b3mir">Дзеркальна точка</button>', '<button class="btn" id="b3best">Best fit</button><button class="btn" id="b3mir">Mirror point</button>'),
 ("<p>Нуль кривої — момент найближчого проходу, він дає положення вздовж траси. Крутизна в нулі дає відстань від траси: що ближче передавач, то різкіший перехід.</p>",
  "<p>The zero crossing is the moment of closest approach and gives the position along the track. The slope at zero gives the distance from the track: the closer the emitter, the sharper the transition.</p>"),
 ("<span>залишок підгонки, СКВ</span>", "<span>fit residual, RMS</span>"),
 ("<span>від траси</span>", "<span>from the track</span>"),
 ('<p>Дзеркальна точка по інший бік траси дає майже ту саму криву. Різниця до <b id="r3mir"></b> виникає через обертання Землі. Для спуфера (шум ~2 Гц) це легко відрізнити. Для глушилки (~60 Гц) — ні, і тоді вирішує AIS.</p>',
  '<p>The mirror point on the other side of the track gives almost the same curve. The difference of up to <b id="r3mir"></b> comes from Earth rotation. For a spoofer (noise ~2 Hz) it is easy to tell apart. For a jammer (~60 Hz) it is not, and the ground segment decides.</p>'),
 ("<h2>Кожен вимір — лінія на карті, перетин — джерело</h2>", "<h2>Each measurement is a line on the map; the crossing is the source</h2>"),
 ('aria-label="Лінії однакового доплера на карті"', 'aria-label="Iso-Doppler lines on the map"'),
 ("<p>Один вимір доплера означає: передавач стоїть десь на лінії, де частота саме така. Супутник рухається, лінія повертається, і через кілька хвилин лінії перетинаються в одній точці.</p>",
  "<p>One Doppler measurement means the emitter is somewhere on the line where the frequency is exactly that. The satellite moves, the line turns, and within a few minutes the lines cross at one point.</p>"),
 ("<span>ліній накопичено</span>", "<span>lines accumulated</span>"),
 ("<span>квадрат MGRS, похибка 95%</span>", "<span>MGRS square, 95% error</span>"),
 ('<h3>Формула</h3><div class="formula">f<sub>D</sub> = −(1/λ) · dρ/dt,  λ = 19,03 см</div><p style="margin-top:8px">ρ — відстань від передавача до супутника. 1 м/с радіальної швидкості дає ~5,25 Гц.</p>',
  '<h3>Formula</h3><div class="formula">f<sub>D</sub> = −(1/λ) · dρ/dt,  λ = 19.03 cm</div><p style="margin-top:8px">ρ is the emitter-to-satellite range. 1 m/s of radial velocity gives ~5.25 Hz.</p>'),
 ("<h3>Чому кілогерци</h3><p>Супутник сам рухається зі швидкістю ~7,6 км/с, тож доплер від наземної точки сягає ±35 кГц. Справжні сигнали мають інший доплер, бо приходять згори від супутників на 20–23 тис. км.</p>",
  "<h3>Why kilohertz</h3><p>The satellite itself moves at ~7.6 km/s, so the Doppler from a ground point reaches ±35 kHz. Genuine signals have a different Doppler because they come from above, from satellites 20,000–23,000 km away.</p>"),
 ("<h3>Що на борту</h3><p>Знімок IQ на 20 мс, пошук за PRN і доплером, порівняння з прогнозом із довіреної навігації. Обчислень вистачає для Falco OBC без FPGA, лише повільніше за реальний час.</p>",
  "<h3>What runs on board</h3><p>A 20 ms IQ snapshot, search over PRN and Doppler, comparison with the prediction from trusted navigation. Falco OBC can do this without an FPGA, only slower than real time.</p>"),
 ("'<p>Не вдалося завантажити дані.</p>'", "'<p>Could not load the data.</p>'"),
 ("$('r3mir').textContent=fmt(D.mirror_maxdiff,0)+' Гц';", "$('r3mir').textContent=fmt(D.mirror_maxdiff,0)+' Hz';"),
 ("const side=d=>`${fmt(Math.abs(d),0)} км ${d<0?'на схід':'на захід'}`;", "const side=d=>`${fmt(Math.abs(d),0)} km ${d<0?'east':'west'}`;"),
 ('fill="var(--mute)">Galileo / GPS, 20–23 тис. км</text>', 'fill="var(--mute)">Galileo / GPS, 20,000–23,000 km</text>'),
 ('font-weight="600">спуфер</text>', 'font-weight="600">spoofer</text>'),
 ("const lbl=f>0?'наближається: частота вища':f<0?'віддаляється: частота нижча':'над передавачем';", "const lbl=f>0?'approaching: frequency higher':f<0?'receding: frequency lower':'over the emitter';"),
 ('fill="var(--mute)">Доплер сигналу спуфера</text>', 'fill="var(--mute)">Doppler of the spoofed signal</text>'),
 ("${fmt(f/1000,2)} кГц</text>", "${fmt(f/1000,2)} kHz</text>"),
 ("'кГц','с від TCA'", "'kHz','s from TCA'"),
 ("const k=v=>(v>0?'+':'')+fmt(v/1000,2)+' кГц';", "const k=v=>(v>0?'+':'')+fmt(v/1000,2)+' kHz';"),
 ("selPrn+' справжній, зеніт'", "selPrn+' genuine, zenith'"),
 ("selPrn+' від спуфера, надир'", "selPrn+' from the spoofer, nadir'"),
 ("fmt(Math.abs(sv-gz)/1000,1)+' кГц'", "fmt(Math.abs(sv-gz)/1000,1)+' kHz'"),
 ("'кГц','',false", "'kHz','',false"),
 ("$('r1zen').textContent=fmt(rz,1)+' Гц';$('r1nad').textContent=fmt(rn/1000,1)+' кГц';", "$('r1zen').textContent=fmt(rz,1)+' Hz';$('r1nad').textContent=fmt(rn/1000,1)+' kHz';"),
 ("v.textContent=rn>200?'сигнал не з орбіти — підробка':'норма';", "v.textContent=rn>200?'not from orbit: spoofed':'normal';"),
 ("sp>1000?fmt(sp/1000,1)+' кГц':fmt(sp,0)+' Гц'", "sp>1000?fmt(sp/1000,1)+' kHz':fmt(sp,0)+' Hz'"),
 ('fill="var(--red2)">найближчий прохід</text>', 'fill="var(--red2)">closest approach</text>'),
 ('fill="var(--mute)">залишок, ±${fmt(rmax,0)} Гц</text>', 'fill="var(--mute)">residual, ±${fmt(rmax,0)} Hz</text>'),
 ("h.rms<1000?fmt(h.rms,1)+' Гц':fmt(h.rms/1000,1)+' кГц'", "h.rms<1000?fmt(h.rms,1)+' Hz':fmt(h.rms/1000,1)+' kHz'"),
 ("${fmt(q.f/1000,1)} кГц</text>", "${fmt(q.f/1000,1)} kHz</text>"),
 ("shown.length+' з '+D.iso.length", "shown.length+' of '+D.iso.length"),
 ("`${D.square.pretty} · ${fmt(D.est.a95_km,2)} км`", "`${D.square.pretty} · ${fmt(D.est.a95_km,2)} km`"),
 ("`Справжнє положення синтетичного спуфера — за ${fmt(D.truth.err_km,2)} км від оцінки.`+(D.truth_box?' Оцінка лежить у заданому квадраті (червоний пунктир).':'')",
  "`The true position of the synthetic spoofer is ${fmt(D.truth.err_km,2)} km from the estimate.`+(D.truth_box?' The estimate lies inside the given square (red dashes).':'')"),
 ("`T${t<0?'−':'+'}${Math.abs(Math.round(t))} с`;$('tCount').textContent=`вимір ${i+1} з ${N}`", "`T${t<0?'−':'+'}${Math.abs(Math.round(t))} s`;$('tCount').textContent=`measurement ${i+1} of ${N}`"),
 ("$('play').textContent='❚❚ Пауза'", "$('play').textContent='❚❚ Pause'"),
 ("$('play').textContent='▶ Пуск'", "$('play').textContent='▶ Play'"),
]
for a, b in T:
    assert a in s, ("MISSING", a[:90]); s = s.replace(a, b)
a = "const fmt=(v,d=1)=>Number(v).toFixed(d).replace('.',',');"
assert a in s; s = s.replace(a, "const fmt=(v,d=1)=>Number(v).toFixed(d);")
s = s.replace("String(v).replace('.',',')", "String(v)")

# ---- AWS console look
a = '<link href="https://fonts.googleapis.com/css2?family=Inter+Tight:wght@500;600;700&family=Inter:wght@400;500;600&display=swap" rel="stylesheet">'
assert a in s; s = s.replace(a, '<link href="https://fonts.googleapis.com/css2?family=IBM+Plex+Sans:wght@400;500;600&family=IBM+Plex+Mono:wght@400;500&display=swap" rel="stylesheet">')
s = s.replace("#e8251a", "#c46fd6")
CSS = """
/* AWS ground-segment console look */
:root,:root[data-theme=light],:root[data-theme=dark]{color-scheme:dark;--bg:#0d1117;--panel:#11161e;--panel2:#161c26;--ink:#d7dee8;--mute:#8a96a8;
 --line:#232c39;--red:#c46fd6;--red2:#d9a3e3;--sea:#0b0f14;--land:#1a212b;--border:#2f3a4a;--acc:#4ea1d3;--green:#4cae6e}
body{font:14.5px/1.55 "IBM Plex Sans",system-ui,sans-serif}
h1,h2,h3{font-family:"IBM Plex Sans",system-ui,sans-serif;font-weight:600}
.hero h1{font-size:clamp(26px,3vw,38px)}
.band h2{font-size:13px;text-transform:uppercase;letter-spacing:.05em}
.foot h3{font-size:12px;text-transform:uppercase;letter-spacing:.05em}
.card{border-radius:3px;border:1px solid var(--line)}
.btn{border-radius:3px;background:var(--panel2);border-color:#2f3a4a;font:500 12.5px "IBM Plex Sans",sans-serif}
.btn.primary{background:var(--panel2);border-color:var(--acc);color:var(--ink)}
.btn[aria-pressed=true]{background:var(--panel2);color:var(--ink);border-color:var(--acc);box-shadow:inset 0 -2px 0 var(--acc)}
.t,.read b,.formula{font-family:"IBM Plex Mono",monospace}
.read{background:var(--bg);border:1px solid var(--line);border-radius:3px}
.read b{font-weight:500;font-size:24px}
.verdict{background:none;border:1px solid var(--red);color:var(--red);border-radius:2px;font:500 12.5px "IBM Plex Mono",monospace}
.verdict.ok{border-color:var(--green);color:var(--green)}
input[type=range]{accent-color:var(--acc)}
.formula{background:var(--bg);border:1px solid var(--line);border-radius:3px}
"""
i = s.index("</style>"); s = s[:i] + CSS + s[i:]

left = [l for l in s.split("\n") if re.search("[А-Яа-яІіЇїЄєҐґ]", l)]
print("cyrillic lines left:", len(left)); [print("  ", l[:160]) for l in left]
Path(__file__).with_name("doppler_template_en.html").write_text(s)
