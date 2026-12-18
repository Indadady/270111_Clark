# -*- coding: utf-8 -*-
from pathlib import Path

p = Path(r"C:\Users\SAMSUNG PC\github\270111_Clark\index.html")
t = p.read_text(encoding="utf-8")

old_start = "        function lineDuration(pixelLength, routeKey) {"
old_end_marker = "        function mapZoom(delta) {"
i0 = t.find(old_start)
i1 = t.find(old_end_marker)
if i0 < 0 or i1 <= i0:
    raise SystemExit(f"markers not found: {i0=} {i1=}")

new_block = r"""        function lineDuration(pixelLength, routeKey) {
            const mobile = isMobileView();
            const allView = routeKey === 'all';
            const min = mobile ? (allView ? 2400 : 4200) : (allView ? 1500 : 2400);
            const max = mobile ? (allView ? 4200 : 8400) : (allView ? 2800 : 4600);
            const pxPerMs = mobile ? (allView ? 0.14 : 0.08) : 0.16;
            return Math.max(min, Math.min(max, pixelLength / pxPerMs));
        }
        function fitLeg(bounds, maxZoom) {
            return new Promise(resolve => {
                if (!currentMap) { resolve(); return; }
                const target = currentMap._getBoundsCenterZoom(bounds, { padding: [48, 48], maxZoom });
                const same = Math.abs(currentMap.getZoom() - target.zoom) < 0.05
                    && currentMap.getCenter().distanceTo(target.center) < 12;
                if (same) { resolve(); return; }
                let done = false;
                const finish = () => {
                    if (done) return;
                    done = true;
                    currentMap.off('moveend', finish);
                    resolve();
                };
                currentMap.once('moveend', finish);
                currentMap.fitBounds(bounds, { padding: [48, 48], maxZoom, duration: 0.45 });
                setTimeout(finish, 900);
            });
        }
        function moveMarkerAlong(marker, polyline, latlngs, duration, mode) {
            return new Promise(resolve => {
                if (!marker || !latlngs || latlngs.length < 2) { resolve(); return; }
                const dists = [0];
                let total = 0;
                for (let i = 1; i < latlngs.length; i++) {
                    total += L.latLng(latlngs[i - 1]).distanceTo(L.latLng(latlngs[i]));
                    dists.push(total);
                }
                if (total === 0) { resolve(); return; }
                const [h0a, h0b] = headingPair(latlngs, 0);
                applyVehicleHeading(marker, h0a, h0b, mode);
                if (polyline) polyline.setLatLngs([latlngs[0]]);
                const start = performance.now();
                const ease = t => t < 0.5 ? 2 * t * t : 1 - Math.pow(-2 * t + 2, 2) / 2;
                function frame(now) {
                    if (marker._aborted) { resolve(); return; }
                    const t = Math.min(1, (now - start) / duration);
                    const target = total * ease(t);
                    let i = 1;
                    while (i < dists.length && dists[i] < target) i++;
                    const a = latlngs[i - 1];
                    const b = latlngs[Math.min(i, latlngs.length - 1)];
                    const span = (dists[i] - dists[i - 1]) || 1;
                    const f = Math.max(0, Math.min(1, (target - dists[i - 1]) / span));
                    const pos = [a[0] + (b[0] - a[0]) * f, a[1] + (b[1] - a[1]) * f];
                    marker.setLatLng(pos);
                    if (polyline) {
                        const drawn = latlngs.slice(0, Math.max(i, 1));
                        drawn.push(pos);
                        polyline.setLatLngs(drawn);
                    }
                    const [ha, hb] = headingPair(latlngs, i - 1);
                    applyVehicleHeading(marker, ha, hb, mode || marker._mode || 'drive');
                    if (t < 1) requestAnimationFrame(frame);
                    else resolve();
                }
                requestAnimationFrame(frame);
            });
        }
        async function drawMap(routeKey) {
            if (!currentMap) return;
            const seq = ++mapDrawSeq;
            clearMapLayers();
            const routeData = routes[routeKey] || routes.all;
            const hintEl = document.getElementById('map-hint');
            if (hintEl) hintEl.textContent = mapHints[routeKey] || mapHints.all;
            setMapDistance('', '', 0, 0);
            const bounds = L.latLngBounds(routeData.points.map(key => spots[key].coords));
            currentMap.fitBounds(bounds, { padding: [50, 50], maxZoom: routeData.maxZoom || 11 });
            setTimeout(() => currentMap.invalidateSize(), 120);
            const legs = [];
            routeData.lines.forEach(lineDef => {
                for (let i = 0; i < lineDef.pts.length - 1; i++) {
                    legs.push({ from: lineDef.pts[i], to: lineDef.pts[i + 1], color: lineDef.color, mode: lineDef.mode || 'drive' });
                }
            });
            if (!legs.length) return;
            const packed = await Promise.all(legs.map(async leg => {
                if (leg.mode === 'air') {
                    const path = [spots[leg.from].coords, spots[leg.to].coords];
                    const meters = pathMeters(path);
                    return { path, meters, seconds: estimateSeconds(meters, 'air') };
                }
                return roadPath([spots[leg.from].coords, spots[leg.to].coords]);
            }));
            if (seq !== mapDrawSeq) return;
            packed.forEach(item => item.path.forEach(pt => bounds.extend(pt)));
            currentMap.fitBounds(bounds, { padding: [50, 50], maxZoom: routeData.maxZoom || 11 });
            await new Promise(r => setTimeout(r, 280));
            if (seq !== mapDrawSeq) return;
            packed.forEach((item, i) => {
                const ghost = L.polyline(item.path, {
                    color: '#94a3b8', weight: 3, opacity: 0.22,
                    dashArray: legs[i].mode === 'air' ? '10,10' : null,
                    lineJoin: 'round', lineCap: 'round'
                }).addTo(currentMap);
                mapLayers.push(ghost);
            });
            const placed = new Set();
            const addPin = (key) => {
                if (!key || placed.has(key)) return;
                placed.add(key);
                const spot = spots[key];
                const marker = L.marker(spot.coords, { icon: pinIcon(spot), zIndexOffset: 200, keyboard: false })
                    .addTo(currentMap)
                    .bindTooltip(spot.title, { direction: 'top', offset: [0, -16] });
                mapLayers.push(marker);
            };
            const legMaxZoom = (leg) => {
                if (leg.mode === 'air') return 5;
                if (routeKey === 'all') return 11;
                return Math.max(routeData.maxZoom || 12, 12);
            };
            addPin(legs[0].from);
            const firstLeg = legs[0];
            const bus = L.marker(spots[firstLeg.from].coords, {
                icon: vehicleIcon(firstLeg.mode, spots[firstLeg.from].coords, spots[firstLeg.to].coords),
                zIndexOffset: 900, keyboard: false, interactive: false
            }).addTo(currentMap);
            bus._aborted = false;
            bus._mode = firstLeg.mode;
            activeBus = bus;
            mapLayers.push(bus);
            for (let i = 0; i < legs.length; i++) {
                if (seq !== mapDrawSeq) return;
                const leg = legs[i];
                const path = packed[i].path;
                const meters = packed[i].meters || pathMeters(path);
                const seconds = packed[i].seconds || estimateSeconds(meters, leg.mode);
                bus._mode = leg.mode;
                bus.setIcon(vehicleIcon(leg.mode, spots[leg.from].coords, spots[leg.to].coords));
                bus.setLatLng(path[0]);
                setMapDistance(leg.from, leg.to, meters, seconds, leg.mode);
                await fitLeg(L.latLngBounds(path), legMaxZoom(leg));
                if (seq !== mapDrawSeq) return;
                const poly = L.polyline([path[0], path[0]], {
                    color: leg.color, weight: leg.mode === 'air' ? 3 : 5, opacity: 0.95,
                    dashArray: leg.mode === 'air' ? '10 8' : null,
                    lineJoin: 'round', lineCap: 'round'
                }).addTo(currentMap);
                mapLayers.push(poly);
                let px = 0;
                for (let p = 1; p < path.length; p++) {
                    const a = currentMap.latLngToContainerPoint(path[p - 1]);
                    const b = currentMap.latLngToContainerPoint(path[p]);
                    px += Math.hypot(b.x - a.x, b.y - a.y);
                }
                const ms = lineDuration(px || 400, routeKey);
                await moveMarkerAlong(bus, poly, path, ms, leg.mode);
                if (seq !== mapDrawSeq) return;
                poly.setLatLngs(path);
                addPin(leg.to);
                await new Promise(r => setTimeout(r, isMobileView() ? 420 : 260));
            }
            if (seq !== mapDrawSeq) return;
            if (bus && currentMap.hasLayer(bus)) currentMap.removeLayer(bus);
            mapLayers = mapLayers.filter(layer => layer !== bus);
            if (activeBus === bus) activeBus = null;
            const finalKeys = routeData.points.filter(k => !HOME_KEYS.includes(k));
            const overviewKeys = finalKeys.length ? finalKeys : routeData.points;
            currentMap.fitBounds(L.latLngBounds(overviewKeys.map(k => spots[k].coords)), {
                padding: [40, 40],
                maxZoom: routeKey === 'all' ? 10 : Math.min(routeData.maxZoom || 12, 12),
                animate: true
            });
            setTimeout(() => currentMap.invalidateSize(), 160);
        }
"""

t = t[:i0] + new_block + t[i1:]

# Remove obsolete animateLine / whenPathReady / fitPath if still present before mapZoom
# (they should have been inside the replaced block)

# Fix schedule tabs to use data-day
t = t.replace(
    """                    <div class="flex flex-wrap border-b bg-slate-50">
                        <button onclick="changeMapAndTab('day1')" class="sched-tab flex-1 min-w-[88px] py-4 font-bold text-sm text-tm border-b-2 border-tm">1일차 (1/11)</button>
                        <button onclick="changeMapAndTab('day2')" class="sched-tab flex-1 min-w-[88px] py-4 font-bold text-sm text-slate-500">2일차 (1/12)</button>
                        <button onclick="changeMapAndTab('day3')" class="sched-tab flex-1 min-w-[88px] py-4 font-bold text-sm text-slate-500">3일차 (1/13)</button>
                        <button onclick="changeMapAndTab('day4')" class="sched-tab flex-1 min-w-[88px] py-4 font-bold text-sm text-slate-500">4일차 (1/14)</button>
                        <button onclick="changeMapAndTab('day5')" class="sched-tab flex-1 min-w-[88px] py-4 font-bold text-sm text-slate-500">5일차 (1/15)</button>
                    </div>""",
    """                    <div class="flex flex-wrap border-b bg-slate-50">
                        <button type="button" data-day="day1" onclick="changeMapAndTab('day1')" class="sched-tab flex-1 min-w-[88px] py-4 font-bold text-sm text-tm border-b-2 border-tm">1일차<br><span class="text-[10px] font-semibold opacity-80">1/11(월)</span></button>
                        <button type="button" data-day="day2" onclick="changeMapAndTab('day2')" class="sched-tab flex-1 min-w-[88px] py-4 font-bold text-sm text-slate-500">2일차<br><span class="text-[10px] font-semibold opacity-80">1/12(화)</span></button>
                        <button type="button" data-day="day3" onclick="changeMapAndTab('day3')" class="sched-tab flex-1 min-w-[88px] py-4 font-bold text-sm text-slate-500">3일차<br><span class="text-[10px] font-semibold opacity-80">1/13(수)</span></button>
                        <button type="button" data-day="day4" onclick="changeMapAndTab('day4')" class="sched-tab flex-1 min-w-[88px] py-4 font-bold text-sm text-slate-500">4일차<br><span class="text-[10px] font-semibold opacity-80">1/14(목)</span></button>
                        <button type="button" data-day="day5" onclick="changeMapAndTab('day5')" class="sched-tab flex-1 min-w-[88px] py-4 font-bold text-sm text-slate-500">5일차<br><span class="text-[10px] font-semibold opacity-80">1/15(금)</span></button>
                    </div>""",
)

# Improve showDayScheduleTab
old_show = """        function showDayScheduleTab(dayId) {
            const schedDay = (dayId && dayId !== 'all') ? dayId : 'day1';
            document.querySelectorAll('.schedule-content').forEach(el => el.classList.add('hidden'));
            const t = document.getElementById(schedDay);
            if (t) { t.classList.remove('hidden'); t.classList.add('animate-fade-in-up'); }
            document.querySelectorAll('.sched-tab').forEach(btn => {
                btn.classList.remove('text-tm', 'border-b-2', 'border-tm');
                btn.classList.add('text-slate-500');
            });
            document.querySelectorAll(`button[onclick="changeMapAndTab('${schedDay}')"]`).forEach(btn => {
                if (btn.classList.contains('sched-tab')) {
                    btn.classList.add('text-tm', 'border-b-2', 'border-tm');
                    btn.classList.remove('text-slate-500');
                }
            });
        }"""

new_show = """        function showDayScheduleTab(dayId) {
            const schedDay = (dayId && dayId !== 'all') ? dayId : 'day1';
            document.querySelectorAll('.schedule-content').forEach(el => {
                el.classList.add('hidden');
                el.classList.remove('animate-fade-in-up');
            });
            const panel = document.getElementById(schedDay);
            if (panel) {
                panel.classList.remove('hidden');
                panel.classList.add('animate-fade-in-up');
            }
            document.querySelectorAll('.sched-tab').forEach(btn => {
                const on = btn.getAttribute('data-day') === schedDay;
                btn.classList.toggle('text-tm', on);
                btn.classList.toggle('border-b-2', on);
                btn.classList.toggle('border-tm', on);
                btn.classList.toggle('text-slate-500', !on);
            });
        }"""

if old_show not in t:
    raise SystemExit("showDayScheduleTab block not found")
t = t.replace(old_show, new_show)

# Day1 meal badges
old_day1_end = """                            <div><h4 class="font-bold">00:45(+1) 클락 도착 · 가이드 미팅</h4></div>
                            <div><h4 class="font-bold">풀빌라 이동 · 체크인 · 휴식</h4></div>
                        </div>
                    </div>"""
new_day1_end = """                            <div><h4 class="font-bold">00:45(+1) 클락 도착 · 가이드 미팅</h4><p class="text-sm text-slate-500 mt-1">현지 로컬 가이드 미팅 후 전용밴 이동</p></div>
                            <div><h4 class="font-bold">풀빌라·호텔 이동 · 체크인 · 휴식</h4><p class="text-sm text-slate-500 mt-1">후보 숙소 1인1실 안내 초안</p></div>
                        </div>
                        <div class="flex flex-wrap gap-2 mt-6 text-xs font-bold">
                            <span class="bg-slate-100 text-slate-500 px-2 py-1 rounded">조: 개별</span>
                            <span class="bg-slate-100 text-slate-500 px-2 py-1 rounded">중: 불포함</span>
                            <span class="bg-slate-100 text-slate-500 px-2 py-1 rounded">석: 불포함</span>
                        </div>
                    </div>"""
if old_day1_end not in t:
    raise SystemExit("day1 end not found")
t = t.replace(old_day1_end, new_day1_end)

# Day5 meal badges
old_day5_end = """                            <div><h4 class="font-bold">06:55 인천 도착</h4><p class="text-sm text-slate-500 mt-1">여정 종료 · 개별 해산</p></div>
                        </div>
                    </div>
                </div>
            </div>
        </section>

        <section id="hotel\""""
new_day5_end = """                            <div><h4 class="font-bold">06:55 인천 도착</h4><p class="text-sm text-slate-500 mt-1">여정 종료 · 개별 해산</p></div>
                        </div>
                        <div class="flex flex-wrap gap-2 mt-6 text-xs font-bold">
                            <span class="bg-slate-100 text-slate-500 px-2 py-1 rounded">조: 기내</span>
                            <span class="bg-slate-100 text-slate-500 px-2 py-1 rounded">중: —</span>
                            <span class="bg-slate-100 text-slate-500 px-2 py-1 rounded">석: —</span>
                        </div>
                    </div>
                </div>
            </div>
        </section>

        <section id="hotel\""""
if old_day5_end not in t:
    raise SystemExit("day5 end not found")
t = t.replace(old_day5_end, new_day5_end)

# Weather + FX UI
old_weather = """                    <div class="bg-gradient-to-br from-blue-500 to-indigo-600 rounded-3xl p-6 text-white shadow-md lg:col-span-1">
                        <h3 class="font-bold text-sm text-blue-100 mb-4"><i class="fa-solid fa-location-dot mr-2"></i>클락 실시간 날씨</h3>
                        <span id="weather-temp" class="text-5xl font-black">--°</span>
                        <p id="weather-desc" class="text-sm text-blue-100 mt-2">연동 중...</p>
                        <p id="clothing-desc" class="text-xs mt-4 bg-white/20 rounded-xl p-3">1월 건기 — 골프 라운드를 위한 통풍·자외선 대비</p>
                        <div id="weekly-forecast" class="flex overflow-x-auto gap-2 mt-4 pt-3 border-t border-white/20"></div>
                        <div id="weather-icon" class="hidden"></div>
                        <div id="clothing-rec-container" class="hidden"><span id="clothing-icon"></span></div>
                    </div>
                    <div class="bg-white rounded-3xl p-6 border border-slate-200 shadow-sm">
                        <h3 class="font-bold text-slate-800 mb-3"><i class="fa-solid fa-coins text-tm mr-2"></i>페소(PHP) 환전 안내</h3>
                        <p id="php-fx-status" class="text-sm text-slate-600 leading-relaxed">환율 데이터 연동 준비 중...</p>
                        <p class="text-xs text-slate-500 mt-3">가이드북에는 견적·환전 금액을 표시하지 않습니다. 소액 페소 + 카드를 권장합니다.</p>
                    </div>"""

new_weather = """                    <div class="bg-gradient-to-br from-blue-500 to-indigo-600 rounded-3xl p-6 text-white shadow-md lg:col-span-1">
                        <h3 class="font-bold text-sm text-blue-100 mb-4"><i class="fa-solid fa-location-dot mr-2"></i>클락 실시간 날씨</h3>
                        <div class="flex items-end gap-3 mb-2">
                            <span id="weather-temp" class="text-5xl font-black leading-none">--°</span>
                            <span id="weather-icon" class="text-2xl mb-1"><i class="fa-solid fa-cloud-sun text-yellow-200"></i></span>
                        </div>
                        <p id="weather-desc" class="text-sm text-blue-100 mt-1">연동 중...</p>
                        <div id="clothing-rec-container" class="relative z-10 bg-white/20 rounded-xl p-3 mt-4 mb-2 backdrop-blur-sm border border-white/20 text-xs font-medium text-white shadow-sm flex items-start gap-2">
                            <i id="clothing-icon" class="fa-solid fa-shirt text-blue-200 mt-0.5"></i>
                            <span id="clothing-desc" class="leading-relaxed">1월 건기 — 골프 라운드용 통풍·자외선 대비 옷차림을 준비하세요.</span>
                        </div>
                        <div id="weekly-forecast" class="flex overflow-x-auto no-scrollbar gap-2 mt-3 pt-3 border-t border-white/20"></div>
                    </div>
                    <div class="bg-white rounded-3xl p-6 border border-slate-200 shadow-sm">
                        <h3 class="font-bold text-slate-800 mb-3"><i class="fa-solid fa-won-sign text-tm mr-1"></i> 체감 환율기 (PHP)</h3>
                        <p id="php-fx-status" class="text-xs text-slate-500 mb-3 leading-relaxed">실시간 환율 연동 중...</p>
                        <div class="flex items-center gap-2 mb-2">
                            <div class="flex-1">
                                <label class="text-[10px] font-bold text-slate-400">페소 (PHP)</label>
                                <input type="number" id="fx-input" placeholder="금액 입력" oninput="calcPhpKrw()" class="w-full bg-slate-50 border border-slate-200 text-sm font-bold rounded-lg px-2 py-2 text-right focus:ring-1 focus:ring-tm outline-none">
                            </div>
                            <span class="text-slate-300 font-bold mt-4">→</span>
                            <div class="flex-1">
                                <label class="text-[10px] font-bold text-slate-400">원화 (KRW)</label>
                                <div id="krw-output" class="w-full bg-blue-50 border border-blue-100 text-sm font-black text-tm rounded-lg px-2 py-2 text-right">0</div>
                            </div>
                        </div>
                        <p class="text-[10px] text-slate-400 text-right">※ 송금·환전 수수료 약 1.5% 반영 · 여행 상품가와 무관</p>
                    </div>"""

if old_weather not in t:
    raise SystemExit("weather block not found")
t = t.replace(old_weather, new_weather)

# Replace initLiveWidgets clothing + FX functions
old_fx = """        async function fetchPhpFxStatus() {
            const el = document.getElementById('php-fx-status');
            if (!el) return;
            try {
                const res = await fetch('https://open.er-api.com/v6/latest/PHP');
                const data = await res.json();
                if (data && data.result === 'success') {
                    el.textContent = '실시간 환율 데이터 연동됨 · 가이드북에는 견적·환전 금액을 표시하지 않습니다. 소액 페소 + 카드 병행을 권장합니다.';
                } else {
                    el.textContent = '환전·결제는 출국 전 담당자 안내를 참고해 주세요. (가이드북 금액 미표시)';
                }
            } catch (e) {
                el.textContent = '환전·결제는 출국 전 담당자 안내를 참고해 주세요. (가이드북 금액 미표시)';
            }
        }
        fetchPhpFxStatus();"""

new_fx = """        let phpExRate = 24;
        async function fetchPhpFxStatus() {
            const el = document.getElementById('php-fx-status');
            if (!el) return;
            try {
                const res = await fetch('https://open.er-api.com/v6/latest/PHP');
                const data = await res.json();
                if (data && data.result === 'success' && data.rates && data.rates.KRW) {
                    phpExRate = data.rates.KRW * 1.015;
                    el.textContent = '실시간 연동 · 1 PHP ≈ ' + Math.round(phpExRate) + '원 (수수료 1.5% 반영)';
                    calcPhpKrw();
                } else {
                    el.textContent = '환율 일시 지연 · 소액 페소 + 카드 병행을 권장합니다.';
                }
            } catch (e) {
                el.textContent = '환율 일시 지연 · 소액 페소 + 카드 병행을 권장합니다.';
            }
        }
        function calcPhpKrw() {
            const input = document.getElementById('fx-input');
            const out = document.getElementById('krw-output');
            if (!input || !out) return;
            const v = parseFloat(input.value);
            out.textContent = (!v || v <= 0) ? '0' : Math.round(v * phpExRate).toLocaleString() + '원';
        }
        window.calcPhpKrw = calcPhpKrw;
        fetchPhpFxStatus();"""

if old_fx not in t:
    raise SystemExit("fx block not found")
t = t.replace(old_fx, new_fx)

# Improve clothing logic in initLiveWidgets
old_clo = """                let clo = "";
                if (temp >= 28) clo = "더운 날씨입니다. 통풍되는 여름 옷차림과 자외선 차단제를 권장합니다.";
                else if (temp >= 22) clo = "1월 클락의 건기 기온입니다. 반팔·얇은 긴팔과 가벼운 겉옷을 준비하세요.";
                else clo = "선선할 수 있습니다. 얇은 자켓이나 가디건을 챙기세요.";
                document.getElementById('clothing-desc').innerText = clo;"""

new_clo = """                let clo = "";
                let cloIcon = "fa-shirt";
                if (code >= 51 && code <= 67) {
                    clo = "비 예보가 있습니다. 방수 겉옷·모자·골프용 우비를 준비하고, 라운드 후 갈아입을 옷을 챙기세요.";
                    cloIcon = "fa-cloud-showers-heavy";
                } else if (temp >= 30) {
                    clo = "매우 더운 날씨입니다. 통풍되는 반팔·모자·선글라스·자외선 차단제를 꼭 준비하세요.";
                    cloIcon = "fa-sun";
                } else if (temp >= 26) {
                    clo = "골프하기 좋은 따뜻한 기온입니다. 반팔·얇은 긴팔과 자외선 차단, 여분의 양말을 권장합니다.";
                    cloIcon = "fa-shirt";
                } else if (temp >= 22) {
                    clo = "1월 클락 건기 기온입니다. 반팔·얇은 긴팔과 새벽 라운드용 가벼운 겉옷을 준비하세요.";
                    cloIcon = "fa-shirt";
                } else {
                    clo = "선선할 수 있습니다. 얇은 자켓·가디건과 긴바지를 챙기세요.";
                    cloIcon = "fa-vest";
                }
                document.getElementById('clothing-desc').innerText = clo;
                const cloIconEl = document.getElementById('clothing-icon');
                if (cloIconEl) cloIconEl.className = 'fa-solid ' + cloIcon + ' text-blue-200 mt-0.5';"""

if old_clo not in t:
    raise SystemExit("clothing block not found")
t = t.replace(old_clo, new_clo)

# weather icon was hidden - update JS that sets weather-icon
t = t.replace(
    """                document.getElementById('weather-icon').innerHTML = `<i class="fa-solid ${cur.i} ${cur.col}"></i>`;
                document.getElementById('weather-desc').innerText = cur.d;
                document.getElementById('weather-icon').classList.remove('animate-bounce');""",
    """                document.getElementById('weather-icon').innerHTML = `<i class="fa-solid ${cur.i} ${cur.col}"></i>`;
                document.getElementById('weather-desc').innerText = cur.d;""",
)
t = t.replace(
    """            } catch (e) {
                wEl.innerHTML = '<p class="text-xs text-rose-200 p-2">날씨 정보를 불러오지 못했습니다.</p>';
                document.getElementById('weather-icon').classList.remove('animate-bounce');
            }""",
    """            } catch (e) {
                if (wEl) wEl.innerHTML = '<p class="text-xs text-rose-200 p-2">날씨 정보를 불러오지 못했습니다.</p>';
                const cd = document.getElementById('clothing-desc');
                if (cd) cd.textContent = '날씨 연동 지연 — 1월 건기 기준 통풍·자외선 대비 옷차림을 준비하세요.';
            }""",
)

# Checklist: fix typo if any, ensure copyEtravelMemo exists
if "function copyEtravelMemo" not in t:
    # insert before renderChecklist
    insert_at = t.find("        const C_KEY = 'tm_clark270111_chk_v1';")
    etravel_fn = """        function copyEtravelMemo() {
            const memo = `필리핀 eTravel 등록 메모
사이트: https://etravel.gov.ph/
입국일: 2027-01-12 (LJ045 도착 기준)
출국일: 2027-01-15
입국공항: Clark International Airport (CRK)
항공: Jin Air LJ045 / LJ046
숙소: THE K GRAND 또는 풀빌라 (담당자 안내)
여행목적: Tourism

※ 출국 전 1인 1건 등록 후 확인서를 캡처해 두세요.`;
            navigator.clipboard.writeText(memo).then(() => showToast('eTravel 입력 메모가 복사되었습니다.')).catch(() => showToast('복사에 실패했습니다. etravel.gov.ph 를 직접 열어 주세요.'));
        }

"""
    t = t[:insert_at] + etravel_fn + t[insert_at:]

# Fix checklist item typo remnants
t = t.replace("얇은 겉옗", "얇은 겉옷")

p.write_text(t, encoding="utf-8")
print("OK patched", p.stat().st_size)
print("has setLatLngs", "polyline.setLatLngs" in t)
print("has calcPhpKrw", "calcPhpKrw" in t)
print("has clothing-rec visible", 'id="clothing-rec-container" class="relative' in t)
print("tight count", t.count("타이트"))
print("animateLine left", "function animateLine" in t)
