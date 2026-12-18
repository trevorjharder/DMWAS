(() => {
  "use strict";

  const districtStyle = { color: "#1b5852", weight: 2, fill: false, interactive: false };
  const districtCentre = [50.8, -126.95];
  const terrainService = "https://datacube.services.geo.ca/ows/mrdem";
  const roadLayer = "WHSE_FOREST_TENURE.FTEN_ROAD_SECTION_LINES_SVW";
  const roadService = `https://openmaps.gov.bc.ca/geo/pub/${roadLayer}/ows`;
  const roadMinZoom = 13; // The provincial layer renders at 1:125,000 or closer.
  const roadStyle = String.raw`<StyledLayerDescriptor xmlns="http://www.opengis.net/sld"
      xmlns:ogc="http://www.opengis.net/ogc" version="1.0.0">
    <NamedLayer><Name>pub:${roadLayer}</Name><UserStyle><FeatureTypeStyle>
      <Rule>
        <LineSymbolizer><Stroke><CssParameter name="stroke">#38a800</CssParameter></Stroke></LineSymbolizer>
      </Rule>
      <Rule>
        <ogc:Filter><ogc:Not><ogc:PropertyIsNull>
          <ogc:PropertyName>ROAD_SECTION_NAME</ogc:PropertyName>
        </ogc:PropertyIsNull></ogc:Not></ogc:Filter>
        <TextSymbolizer>
          <Label>
            <ogc:Function name="strTrim">
              <ogc:Function name="strReplace">
                <ogc:PropertyName>ROAD_SECTION_NAME</ogc:PropertyName>
                <ogc:Literal>(?i)\(\s*R[0-9]{5}\s*\)|\bR[0-9]{5}\b|\bpreviously\b\s*</ogc:Literal>
                <ogc:Literal></ogc:Literal>
                <ogc:Literal>true</ogc:Literal>
              </ogc:Function>
            </ogc:Function>
          </Label>
          <Font>
            <CssParameter name="font-family">Liberation Sans</CssParameter>
            <CssParameter name="font-size">13</CssParameter>
            <CssParameter name="font-weight">bold</CssParameter>
          </Font>
          <LabelPlacement><LinePlacement /></LabelPlacement>
          <Fill><CssParameter name="fill">#111111</CssParameter></Fill>
          <VendorOption name="autoWrap">100</VendorOption>
          <VendorOption name="spaceAround">10</VendorOption>
          <VendorOption name="goodnessOfFit">0.3</VendorOption>
          <VendorOption name="group">true</VendorOption>
        </TextSymbolizer>
      </Rule>
    </FeatureTypeStyle></UserStyle></NamedLayer>
  </StyledLayerDescriptor>`;
  const copyright = '<a href="https://open.canada.ca/en/open-government-licence-canada/">Natural Resources Canada</a>';
  const districtCredit = '<a href="https://open.canada.ca/data/en/dataset/d1aff64e-dbfe-45a6-af97-582b7f6418b9">Province of British Columbia</a>';
  const roadCredit = '<a href="https://catalogue.data.gov.bc.ca/dataset/243c94a1-f275-41dc-bc37-91d8a2b26e10">B.C. forest tenure roads</a>';

  async function get(origin, signal) {
    const response = await fetch(origin, { signal, credentials: "same-origin" });
    if (!response.ok) {
      throw new Error("Map data unavailable");
    }
    return response.json();
  }

  function decoratePeakName(element, mountain) {
    element.textContent = mountain.name;
    element.classList.toggle("bc-bagged-name", mountain.personal?.status === "bagged");
  }

  function markerIcon(mountain) {
    if (!mountain.personal) {
      return null;
    }
    const indicators = { unbagged: "○", wishlist: "★", bagged: "✓" };
    const state = mountain.personal.status;
    const symbol = Object.hasOwn(indicators, state) ? indicators[state] : indicators.unbagged;
    const kind = Object.hasOwn(indicators, state) ? state : "unbagged";
    const mark = document.createElement("span");
    mark.className = "bc-peak-marker bc-peak-marker--" + kind;
    mark.setAttribute("aria-hidden", "true");
    mark.textContent = symbol;
    return L.divIcon({ className: "bc-marker-shell", html: mark, iconSize: [28, 28], iconAnchor: [14, 14] });
  }

  function popupFor(mountain, wishlistTemplate) {
    const popup = document.createElement("div");
    const heading = document.createElement("strong");
    const link = document.createElement("a");
    link.href = mountain.url;
    decoratePeakName(link, mountain);
    heading.append(link);
    popup.append(heading);
    if (mountain.personal?.wished) {
      const state = document.createElement("p");
      state.textContent = "On wishlist";
      popup.append(state);
    }
    const details = [
      [mountain.elevation_m, "Elevation", "m"],
      [mountain.prominence_m, "Prominence", "m"],
      [mountain.isolation_km, "Isolation", "km"],
    ];
    for (const [value, label, unit] of details) {
      if (value !== null) {
        const fact = document.createElement("p");
        fact.textContent = label + ": " + value + " " + unit;
        popup.append(fact);
      }
    }
    if (mountain.bag_url) {
      const actions = document.createElement("div");
      actions.className = "bc-peak-actions";
      if (mountain.wishlist_url && wishlistTemplate) {
        const wishlist = wishlistTemplate.content.firstElementChild.cloneNode(true);
        wishlist.action = mountain.wishlist_url;
        actions.append(wishlist);
      }
      const bag = document.createElement("a");
      bag.className = "bc-button";
      bag.href = mountain.bag_url;
      bag.dataset.bagAscent = "";
      bag.setAttribute("aria-haspopup", "dialog");
      bag.textContent = mountain.personal.ascents ? "Record another ascent" : "Bag this peak";
      actions.append(bag);
      popup.append(actions);
    }
    return popup;
  }

  function labelOptions(map, point, name, occupied) {
    if (map.getZoom() < 12) {
      return { permanent: false };
    }
    const position = map.latLngToContainerPoint(point);
    const bounds = L.bounds(
      [position.x + 10, position.y - 28],
      [position.x + Math.max(85, name.length * 8), position.y + 12],
    );
    if (occupied.some((previous) => previous.intersects(bounds))) {
      return { permanent: false };
    }
    occupied.push(bounds);
    return { permanent: true, direction: "right", offset: [10, 0] };
  }

  function addFullscreen(map) {
    const panel = document.querySelector("#mountain-map-panel");
    const button = document.querySelector("#mountain-map-fullscreen");
    const fallbackClass = "bc-map-panel--expanded";

    function sync() {
      const expanded = document.fullscreenElement === panel || panel.classList.contains(fallbackClass);
      button.setAttribute("aria-pressed", String(expanded));
      button.textContent = expanded ? "Exit fullscreen" : "Fullscreen";
      requestAnimationFrame(() => map.invalidateSize());
    }

    function setFallback(expanded) {
      panel.classList.toggle(fallbackClass, expanded);
      document.body.classList.toggle("bc-map-expanded", expanded);
      sync();
    }

    button.addEventListener("click", async () => {
      if (document.fullscreenElement === panel) {
        await document.exitFullscreen();
      } else if (panel.classList.contains(fallbackClass)) {
        setFallback(false);
      } else if (document.fullscreenEnabled && panel.requestFullscreen) {
        try {
          await panel.requestFullscreen();
        } catch {
          setFallback(true);
        }
      } else {
        setFallback(true);
      }
    });
    document.addEventListener("fullscreenchange", sync);
    document.addEventListener("keydown", (event) => {
      if (event.key === "Escape" && panel.classList.contains(fallbackClass) && !panel.querySelector("dialog[open]")) {
        setFallback(false);
        button.focus();
      }
    });
    button.hidden = false;
  }

  function startPublicMap(element) {
    const status = document.querySelector("#mountain-map-status");
    const form = document.querySelector("#mountain-filters");
    const wishlistTemplate = document.querySelector("#mountain-map-wishlist");
    const locate = document.querySelector("#mountain-map-location");
    const map = L.map(element, { minZoom: 6, maxZoom: 16, scrollWheelZoom: true })
      .setView(districtCentre, 8);
    addFullscreen(map);
    const mapPath = element.dataset.basemap;
    const tileOptions = { attribution: copyright, maxNativeZoom: 15, referrerPolicy: "no-referrer" };
    const base = L.tileLayer(mapPath + "CBMT_CBCT_GEOM_3857/MapServer/tile/{z}/{y}/{x}", tileOptions);
    const terrain = L.tileLayer.wms(terrainService, {
      layers: "dtm-hillshade", format: "image/png", transparent: true, version: "1.3.0",
      attribution: copyright, opacity: 0.32, maxNativeZoom: 13, pane: "terrain",
      referrerPolicy: "no-referrer",
    });
    const roads = L.tileLayer.wms(roadService, {
      layers: "pub:" + roadLayer, format: "image/png", transparent: true, version: "1.3.0",
      sld_body: roadStyle,
      attribution: roadCredit, minZoom: roadMinZoom, pane: "road-lines", referrerPolicy: "no-referrer",
    });
    const roadOverlay = L.layerGroup([roads]);
    map.createPane("terrain").style.zIndex = 220;
    map.createPane("road-lines").style.zIndex = 225;
    map.createPane("map-labels").style.zIndex = 230;
    const names = L.tileLayer(mapPath + "CBCT_TXT_3857/MapServer/tile/{z}/{y}/{x}", {
      ...tileOptions, pane: "map-labels",
    });
    base.addTo(map);
    terrain.addTo(map);
    roadOverlay.addTo(map);
    names.addTo(map);
    L.control.layers(null, { "Shaded relief": terrain, "Forest tenure roads": roadOverlay }, { collapsed: true }).addTo(map);
    const markers = L.markerClusterGroup({ showCoverageOnHover: false, maxClusterRadius: 45 }).addTo(map);
    map.attributionControl.addAttribution(districtCredit);

    let request;
    let delay;
    let districtBounds;
    const peakBounds = element.dataset.peakBounds ? L.latLngBounds(JSON.parse(element.dataset.peakBounds)) : null;
    let issue = "";
    let roadTilesFailed = false;
    let resultMessage = "Loading published mountains…";
    const showStatus = () => {
      let roadMessage = "";
      if (map.hasLayer(roadOverlay)) {
        if (map.getZoom() < roadMinZoom) {
          roadMessage = "Zoom in to see forest tenure roads.";
        } else if (roadTilesFailed) {
          roadMessage = "Some forest tenure road tiles are unavailable.";
        }
      }
      status.textContent = [resultMessage, issue, roadMessage].filter(Boolean).join(" ");
    };
    roads.on("loading", () => { roadTilesFailed = false; });
    roads.on("tileerror", () => { roadTilesFailed = true; });
    roads.on("load", showStatus);
    map.on("zoomend overlayadd overlayremove", showStatus);
    showStatus();

    async function loadMountains() {
      request?.abort();
      const pending = new AbortController();
      request = pending;
      const query = new URLSearchParams(new FormData(form));
      const bounds = map.getBounds();
      query.set("bbox", [bounds.getWest(), bounds.getSouth(), bounds.getEast(), bounds.getNorth()]
        .map((value) => value.toFixed(6)).join(","));
      try {
        const data = await get(element.dataset.mountains + "?" + query, pending.signal);
        if (pending.signal.aborted) {
          return;
        }
        const occupied = [];
        const points = data.mountains.map((mountain) => {
          const point = [mountain.latitude, mountain.longitude];
          const accessibleName = [mountain.name, mountain.personal?.label].filter(Boolean).join(", ");
          const icon = markerIcon(mountain);
          const marker = L.marker(point, { alt: mountain.name, title: mountain.name, ...(icon ? { icon } : {}) });
          marker.on("add", () => marker.getElement()?.setAttribute("aria-label", accessibleName));
          const label = document.createElement("span");
          decoratePeakName(label, mountain);
          marker.bindTooltip(label, labelOptions(map, point, mountain.name, occupied));
          marker.bindPopup(popupFor(mountain, wishlistTemplate));
          return marker;
        });
        markers.clearLayers().addLayers(points);
        const count = data.mountains.length;
        resultMessage = data.truncated ? "Zoom in to see more mountains in this area."
          : count + (count === 1 ? " mountain in view." : " mountains in view.");
      } catch (error) {
        if (pending.signal.aborted) {
          return;
        }
        markers.clearLayers();
        resultMessage = "Could not load map markers. The mountain list is still available.";
      }
      showStatus();
    }

    const gpsToggle = document.getElementById("gps-overlay");
    if (gpsToggle) {
      const group = L.layerGroup().addTo(map);
      const status = document.getElementById("gps-layer-status");
      const colors = { Hiking: "#137239", "Off-trail": "#137239", Scrambling: "#c65800",
        Mountaineering: "#c12226", "Road access": "#51575c", "Winter travel": "#1463cd", Traverse: "#7633a6" };
      let pending;
      async function loadTracks() {
        pending?.abort();
        group.clearLayers();
        status.textContent = "";
        if (!gpsToggle.checked) return;
        pending = new AbortController();
        const { signal } = pending;
        status.textContent = "Loading tracks…";
        try {
          const url = new URL(gpsToggle.dataset.url, location.href);
          url.searchParams.set("bbox", map.getBounds().toBBoxString());
          const response = await fetch(url, { signal, cache: "no-store" });
          if (!response.ok) throw Error();
          const data = await response.json();
          if (signal.aborted) return;
          for (const track of data.tracks) {
            const planned = track.origin === "Planned";
            const label = [track.name, track.travel, planned ? "Planned · Unconfirmed" : track.origin].join(" · ");
            const link = document.createElement("a");
            link.href = track.url;
            link.textContent = label;
            L.polyline(track.lines.map(line => line.map(([lon, lat]) => [lat, lon])), {
              color: colors[track.travel], weight: 5,
              dashArray: planned ? "1 9" : track.travel === "Off-trail" ? "12 8" : null
            }).bindPopup(link).addTo(group);
          }
          status.textContent = data.tracks.length + (data.tracks.length === 1 ? " track" : " tracks") +
            (data.truncated ? " · Zoom in for more" : "");
        } catch {
          if (!signal.aborted) status.textContent = "Tracks unavailable. Try again.";
        }
      }
      gpsToggle.addEventListener("change", loadTracks);
      map.on("moveend", loadTracks);
      loadTracks();
    }
    map.on("moveend", () => {
      clearTimeout(delay);
      delay = setTimeout(loadMountains, 180);
    });
    document.addEventListener("backcountry:ascent-saved", () => {
      clearTimeout(delay);
      element.focus({ preventScroll: true });
      loadMountains();
    });
    base.once("tileerror", () => {
      issue = "Some basemap tiles are unavailable.";
      showStatus();
    });
    get(element.dataset.boundary).then((feature) => {
      const outline = L.geoJSON(feature, { style: districtStyle }).addTo(map);
      districtBounds = outline.getBounds();
      const coverage = L.latLngBounds(districtBounds.getSouthWest(), districtBounds.getNorthEast());
      if (peakBounds) {
        coverage.extend(peakBounds);
      }
      map.setMaxBounds(coverage.pad(0.45));
      map.fitBounds(coverage, { padding: [20, 20], animate: false });
      if (navigator.geolocation) {
        locate.hidden = false;
      }
    }).catch(() => {
      if (peakBounds) {
        map.fitBounds(peakBounds, { padding: [20, 20], animate: false, maxZoom: 12 });
      }
      issue = "The district outline is unavailable.";
      showStatus();
    });
    loadMountains();

    locate.addEventListener("click", () => {
      navigator.geolocation.getCurrentPosition(({ coords }) => {
        const position = L.latLng(coords.latitude, coords.longitude);
        if (!districtBounds?.contains(position)) {
          issue = "Your location is outside the district map.";
          showStatus();
          return;
        }
        issue = "";
        map.setView(position, 12);
      }, () => {
        issue = "Your location could not be determined.";
        showStatus();
      }, { enableHighAccuracy: false, timeout: 7000 });
    });
  }

  function startEditorMap(element) {
    const lat = document.querySelector("#mountain-latitude");
    const lon = document.querySelector("#mountain-longitude");
    const status = document.querySelector("#mountain-editor-status");
    const map = L.map(element, { minZoom: 6, maxZoom: 16, scrollWheelZoom: false })
      .setView(districtCentre, 8);
    const pin = L.marker(districtCentre);
    const setPin = () => {
      const latitude = Number(lat.value);
      const longitude = Number(lon.value);
      if (lat.value.trim() && lon.value.trim() && Number.isFinite(latitude) && Number.isFinite(longitude)
          && Math.abs(latitude) <= 90 && Math.abs(longitude) <= 180) {
        pin.setLatLng([latitude, longitude]).addTo(map);
      } else {
        pin.remove();
      }
    };
    get(element.dataset.boundary).then((feature) => {
      const outline = L.geoJSON(feature, { style: districtStyle }).addTo(map);
      setPin();
      const bounds = outline.getBounds();
      if (map.hasLayer(pin)) {
        bounds.extend(pin.getLatLng());
      }
      map.fitBounds(bounds, { padding: [14, 14], animate: false });
    }).catch(() => {
      status.textContent = "The district outline could not load. Enter coordinates directly.";
      setPin();
    });
    for (const field of [lat, lon]) {
      field.addEventListener("change", setPin);
    }
    map.on("click", ({ latlng }) => {
      lat.value = latlng.lat.toFixed(7);
      lon.value = latlng.lng.toFixed(7);
      setPin();
      status.textContent = "Draft coordinates updated. Save the record to validate them.";
    });
  }

  const publicMap = document.querySelector("#mountain-map");
  const editorMap = document.querySelector("#mountain-editor-map");
  if (window.L && publicMap) {
    startPublicMap(publicMap);
  }
  if (window.L && editorMap) {
    startEditorMap(editorMap);
  }
})();
