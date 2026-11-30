# Fuentes oficiales (versión abierta) 0.3.4. Hecho por Jurium. Licencia MIT (LICENSE).
"""Calculadoras del despacho (plazos, intereses, recargos, plazos de pago, despido, embargo, prorrata del IVA, costas).
Antes de calcular, cada una lee en el BOE los artículos de los que sale y usa los números de su texto vigente (motor
'norma'); lo que cambia cada año (festivos, SMI, tipos de interés) también se lee del BOE. Un catálogo y una sola
herramienta 'calcular' las sirven todas. Son ayudas al cálculo: el criterio y la comprobación son del profesional."""
from __future__ import annotations

import calendar
import inspect
import math
import re
import time
from datetime import date, datetime, timedelta

import boe
from boe import WEB, _sin_acentos, fecha_aaaammdd
from red import FuenteError, analizar_xml, texto
from verificar import _llano as _llano_cifras  # sin tildes, minúsculas y los números en letra como cifras

# Resolución anual de la Dirección General de Trabajo con las fiestas laborales (nacionales y autonómicas). Las
# conocidas van fijas; las demás se buscan en el BOE por su título.
FIESTAS = {2025: "BOE-A-2024-21316", 2026: "BOE-A-2025-21667", 2027: "BOE-A-2026-21254"}
_CCAA = {"andalucia": "andaluc", "aragon": "aragon", "asturias": "asturias", "principado de asturias": "asturias",
         "baleares": "balears", "illes balears": "balears", "islas baleares": "balears", "canarias": "canarias",
         "cantabria": "cantabria", "castilla-la mancha": "mancha", "castilla la mancha": "mancha",
         "castilla y leon": "leon", "cataluna": "catalu", "catalunya": "catalu", "extremadura": "extremadura",
         "galicia": "galicia", "madrid": "madrid", "comunidad de madrid": "madrid", "murcia": "murcia",
         "region de murcia": "murcia", "navarra": "navarra", "comunidad foral de navarra": "navarra",
         "pais vasco": "vasco", "euskadi": "vasco", "la rioja": "rioja", "rioja": "rioja", "valencia": "valencia",
         "comunitat valenciana": "valencia", "comunidad valenciana": "valencia", "ceuta": "ceuta", "melilla": "melilla"}
_MESES = {m: i for i, m in enumerate(("enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto",
                                       "septiembre", "octubre", "noviembre", "diciembre"), 1)}
_DIAS = ("lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo")
_cache: dict[int, tuple[str, list[str], list[tuple[date, str, list[str]]]]] = {}

_REGLAS_PLAZO = {  # tipo -> [(cita, ley, artículo, {regla: texto que debe seguir en el artículo vigente})]
    "administrativo": [("art. 30 Ley 39/2015 (cómputo de plazos)", "Ley 39/2015", "30", {
        "días hábiles sin sábados, domingos ni festivos": r"excluyendose del computo los sabados, los domingos y los declarados festivos",
        "desde el día siguiente": r"a partir del dia siguiente a aquel en que tenga lugar la notificacion",
        "sin día equivalente, el último del mes": r"el plazo expira el ultimo dia del mes",
        "último día inhábil: prórroga": r"ultimo dia del plazo sea inhabil, se entendera prorrogado"})],
    "procesal": [("art. 130.2 LEC (días inhábiles)", "LEC", "130", {
        "del 24 de diciembre al 6 de enero": r"24 de diciembre y el 6 de enero",
        "agosto": r"dias del mes de agosto"}),
        ("art. 133 LEC (cómputo de plazos)", "LEC", "133", {
            "se excluyen los inhábiles": r"se excluiran los inhabiles",
            "prórroga al siguiente hábil": r"prorrogados hasta el siguiente habil"})],
    "laboral": [("art. 43.4 LRJS (agosto y 24-dic a 6-ene)", "Ley 36/2011", "43", {
        "agosto y Navidad inhábiles salvo excepciones": r"agosto y los dias que median entre el 24 de diciembre y el 6 de enero",
        "excepción del despido": r"salvo en las modalidades procesales de despido"}),
        ("art. 133 LEC (cómputo, supletorio)", "LEC", "133", {"prórroga al siguiente hábil": r"prorrogados hasta el siguiente habil"})],
    "civil": [("art. 5 Código Civil", "CC", "5", {"no se excluyen los inhábiles": r"no se excluyen los dias inhabiles",
                                                  "meses de fecha a fecha": r"se computaran de fecha a fecha"})],
}


# ---------- Motor: la normativa se lee ANTES de calcular ----------
# Cada calculadora declara de qué artículos sale y qué números saca de su texto (porcentajes, días, topes). Antes de
# calcular se lee el texto VIGENTE en el BOE y se usan los números que dice hoy: si la ley cambia, la calculadora se
# actualiza sola y lo avisa. Si una regla ya no se reconoce en el texto, el resultado sale como "a revisar" (no fiable)
# en vez de dar una cifra que puede estar desfasada. Los valores conocidos solo sirven de respaldo si el BOE no responde.
_LEIDOS: dict[tuple[str, str], tuple[float, dict]] = {}


def _articulo(ley: str, articulo_: str) -> dict:
    """El artículo vigente, leído como mucho una vez cada 6 horas por trabajador."""
    clave = (ley, articulo_)
    if clave in _LEIDOS and time.monotonic() - _LEIDOS[clave][0] < 6 * 3600:
        return _LEIDOS[clave][1]
    a = boe.articulo(ley, articulo_, 100_000)
    _LEIDOS[clave] = (time.monotonic(), a)
    return a


def _num(v: float) -> str:
    return f"{v:g}".replace(".", ",")


def norma(cita: str, ley: str, articulo_: str, valores: dict | None = None, reglas: dict | None = None) -> tuple[dict, dict]:
    """Lee el artículo vigente y saca de su texto los valores del cálculo.
    valores: {nombre: (regex con un grupo numérico sobre el texto llano, valor conocido)}; reglas: {nombre: regex que debe
    aparecer}. Devuelve (valores, ficha de la comprobación)."""
    valores, reglas = valores or {}, reglas or {}
    try:
        a = _articulo(ley, articulo_)
    except (FuenteError, ValueError) as e:
        return ({k: c for k, (_, c) in valores.items()},
                {"cita": cita, "estado": f"no se pudo leer en el BOE ahora ({str(e)[:90]}): se calcula con los valores "
                                         "conocidos; compruébalo", "fiable": False})
    texto = _llano_cifras(a["texto"][:300_000])
    leidos, cambios, faltan = {}, [], []
    for k, (rx, conocido) in valores.items():
        m = re.search(rx, texto)
        if m:
            leidos[k] = float(m.group(1).replace(",", "."))
            if leidos[k] != conocido:
                cambios.append(f"{k} {_num(conocido)} -> {_num(leidos[k])}")
        else:
            leidos[k] = conocido
            faltan.append(k)
    faltan += [k for k, rx in reglas.items() if not re.search(rx, texto)]
    estado = "comprobado en el texto vigente"
    if cambios:
        estado = "LA NORMA HA CAMBIADO; se calcula con el texto vigente: " + "; ".join(cambios)
    if faltan:
        estado = (estado + ". " if cambios else "") + f"no reconozco en el texto vigente: {', '.join(faltan)} (revisa el artículo)"
    pendientes = [x for x in a["avisos"][1:] if "aún no rigen" in x or "efectos en fechas" in x or "derogad" in x.lower()]
    from relaciones import estado_decreto_ley  # la redacción de un RDL no convalidado puede decaer
    rdl = estado_decreto_ley(a["norma_de_esta_version"])
    if rdl and rdl["convalidado"] is not True:
        pendientes.insert(0, f"esta redacción la dio el {rdl['norma']}, {rdl['estado']}")
    return leidos, {"cita": cita, "fuente": a["fuente"], "redaccion_vigente_desde": a["version_vigente_desde"],
                    "dada_por": a["norma_de_esta_version"], **({"decreto_ley": rdl["estado"]} if rdl else {}),
                    "comprobado": date.today().isoformat(), "estado": estado,
                    "fiable": not faltan, **({"atencion": pendientes[:2]} if pendientes else {})}


def _con_normas(r: dict, fichas: list[dict]) -> dict:
    """Pone en el resultado la normativa comprobada y, si algo no cuadra, lo dice delante."""
    r["normativa_comprobada"] = fichas
    if any(not f.get("fiable", True) for f in fichas):
        r = {"resultado": "A REVISAR: no se pudo comprobar toda la normativa del cálculo (ver normativa_comprobada)", **r}
    elif any("CAMBIADO" in f["estado"] or f.get("atencion") for f in fichas):
        r = {"resultado": "calculado con la normativa vigente, que ha cambiado o tiene una reforma pendiente (ver "
                          "normativa_comprobada)", **r}
    return r


def _fecha(f: str, campo: str) -> date:
    try:
        return datetime.strptime(fecha_aaaammdd(f), "%Y%m%d").date()
    except ValueError as e:
        raise ValueError(f"{campo}: {e}") from None


def _id_fiestas(anio: int) -> str:
    if anio in FIESTAS:
        return FIESTAS[anio]
    _, docs = boe.buscar_boe_web(f"fiestas laborales para el año {anio}", seccion="1",
                                 desde=f"{anio - 1}-06-01", hasta=f"{anio}-03-31", max_resultados=10)
    for d in docs:
        if "direccion general de trabajo" in _sin_acentos(d["titulo"]).lower() and str(anio) in d["titulo"]:
            FIESTAS[anio] = d["id"]
            return d["id"]
    raise FuenteError(f"El BOE aún no tiene la relación de fiestas laborales de {anio} (la publica la Dirección General "
                      "de Trabajo hacia octubre del año anterior): no se puede calcular con festivos de ese año.")


def _fiestas(anio: int) -> tuple[str, list[str], list[tuple[date, str, list[str]]]]:
    """(id BOE, comunidades en el orden de la tabla, [(fecha, nombre, marca por comunidad)])."""
    if anio in _cache:
        return _cache[anio]
    ident = _id_fiestas(anio)
    raiz = analizar_xml(texto(f"{WEB}/diario_boe/xml.php?id={ident}"))
    tabla = raiz.find(".//table")
    filas_cab = tabla.findall(".//thead/tr") if tabla is not None else []
    if not filas_cab:
        raise FuenteError(f"La resolución de fiestas de {anio} ({ident}) no trae la tabla esperada.")
    ccaa = [" ".join(_sin_acentos("".join(th.itertext())).lower().split()) for th in filas_cab[-1].findall("th")]
    filas, mes = [], 0
    for tr in tabla.findall(".//tbody/tr")[:200]:
        tds = tr.findall("td")
        if not tds:
            continue
        primera = " ".join("".join(tds[0].itertext()).split())
        llano = _sin_acentos(primera).lower().strip(" .")
        if llano in _MESES:
            mes = _MESES[llano]
            continue
        m = re.match(r"([0-9]{1,2})\s+(.{1,120})", primera)
        if not m or not mes:
            continue
        try:
            dia = date(anio, mes, int(m.group(1)))
        except ValueError:
            continue
        filas.append((dia, m.group(2).strip(" ."), ["".join(td.itertext()).strip() for td in tds[1:]]))
    if len(filas) < 8 or len(ccaa) < 17:
        raise FuenteError(f"La resolución de fiestas de {anio} ({ident}) no tiene la forma esperada; no se calcula.")
    _cache[anio] = (ident, ccaa, filas)
    return _cache[anio]


def _columna(ccaa: list[str], comunidad: str) -> int | None:
    if not comunidad.strip():
        return None
    clave = _CCAA.get(" ".join(_sin_acentos(comunidad).lower().replace("comunidad autonoma de ", "").split()))
    if not clave:
        raise ValueError(f"comunidad: no reconozco {comunidad[:40]!r}. Usa el nombre de la comunidad autónoma "
                         "('Madrid', 'Cataluña', 'Comunitat Valenciana', 'Andalucía', 'Ceuta'...).")
    col = next((i for i, c in enumerate(ccaa) if clave in c), None)
    if col is None:
        raise FuenteError("La tabla de fiestas no trae esa comunidad con el nombre esperado.")
    return col


def festivos(anio: int, comunidad: str = "") -> tuple[dict[date, str], str]:
    """Festivos de un año: nacionales (los de todas las comunidades) y, con comunidad, también los autonómicos."""
    ident, ccaa, filas = _fiestas(anio)
    col = _columna(ccaa, comunidad)
    return ({f: n for f, n, marcas in filas if (marcas[col] if col is not None and col < len(marcas) else all(marcas))},
            ident)


def _sumar_meses(d: date, meses: int) -> date:
    m = d.month - 1 + meses
    anio, mes = d.year + m // 12, m % 12 + 1
    return date(anio, mes, min(d.day, calendar.monthrange(anio, mes)[1]))  # sin día equivalente: el último del mes


def calcular_plazo(fecha: str, cantidad: int, unidad: str = "dias", tipo: str = "administrativo", comunidad: str = "",
                   festivos_locales: str = "", naturales: bool = False, urgente: bool = False) -> dict:
    """fecha: la de la notificación. unidad: dias, meses o anios. tipo: administrativo (también tributario), procesal,
    laboral o civil. comunidad: la de la sede (sin ella, solo festivos nacionales). festivos_locales: 'AAAA-MM-DD, ...'.
    urgente: actuación urgente (LEC 131.2) o modalidad laboral del art. 43.4 LRJS (despido...): agosto y Navidad hábiles."""
    tipo = _sin_acentos(tipo.strip().lower())
    unidad = {"dia": "dias", "dias": "dias", "mes": "meses", "meses": "meses", "ano": "anios", "anos": "anios",
              "anio": "anios", "anios": "anios"}.get(_sin_acentos(unidad.strip().lower()))
    if tipo in ("tributario", "fiscal"):
        tipo = "administrativo"
    if tipo not in _REGLAS_PLAZO:
        raise ValueError("tipo: administrativo (también tributario), procesal, laboral o civil.")
    if not unidad:
        raise ValueError("unidad: dias, meses o anios.")
    cantidad = int(cantidad)
    if not 1 <= cantidad <= (400 if unidad == "dias" else 120 if unidad == "meses" else 20):
        raise ValueError("cantidad fuera de rango (hasta 400 días, 120 meses o 20 años).")
    inicio = _fecha(fecha, "fecha")
    locales = {}
    for f in [x for x in re.split(r"[;,\s]+", festivos_locales or "") if x][:30]:
        locales[_fecha(f, "festivos_locales")] = "festivo local (indicado por el usuario)"
    avisos, fuentes, cache = [], {}, {}

    def festivo(d: date) -> str | None:
        if d.year not in cache:
            cache[d.year], ident = festivos(d.year, comunidad)
            fuentes[d.year] = f"{WEB}/diario_boe/txt.php?id={ident}"
        return locales.get(d) or cache[d.year].get(d)

    def inhabil(d: date) -> str | None:
        if tipo == "civil" or (tipo == "administrativo" and naturales):
            return None
        if d.weekday() >= 5:
            return _DIAS[d.weekday()]
        if tipo in ("procesal", "laboral") and not urgente:
            if d.month == 8:
                return "agosto (inhábil a efectos procesales)"
            if (d.month, d.day) >= (12, 24) or (d.month, d.day) <= (1, 6):
                return "del 24 de diciembre al 6 de enero (inhábil a efectos procesales)"
        return festivo(d)

    saltados = []
    if unidad == "dias":
        d, n = inicio, 0
        while n < cantidad:
            d += timedelta(days=1)
            motivo = inhabil(d)
            if motivo:
                saltados.append((d, motivo))
            else:
                n += 1
        vence = d
    else:
        vence = _sumar_meses(inicio, cantidad * (12 if unidad == "anios" else 1))
    # Si el último día es inhábil, al primer hábil siguiente (salvo en el cómputo civil, que no excluye inhábiles).
    prorroga = None
    if tipo != "civil":
        cierre = (lambda d: d.weekday() >= 5 or festivo(d)) if (tipo == "administrativo" and naturales) else inhabil
        while (motivo := cierre(vence)):
            prorroga = prorroga or (vence, motivo if isinstance(motivo, str) else _DIAS[vence.weekday()])
            vence += timedelta(days=1)
    if tipo != "civil":
        if not comunidad.strip():
            avisos.append("Sin comunidad: solo se han excluido los festivos NACIONALES. Indica la comunidad (la de la sede "
                          "del órgano) para excluir también los autonómicos.")
        if not locales:
            avisos.append("No se han incluido festivos LOCALES (el BOE no los recoge): si hay alguno en el plazo, pásalo "
                          "en festivos_locales (los publica el boletín de la comunidad o de la provincia).")
    if tipo == "administrativo":
        avisos.append("Si el día es hábil donde reside el interesado e inhábil en la sede del órgano, o al revés, es "
                      "inhábil (art. 30.6 Ley 39/2015). Los plazos de la AGE y de cada comunidad siguen su calendario de "
                      "días inhábiles, basado en estas fiestas laborales (art. 30.7).")
    if tipo in ("procesal", "laboral"):
        avisos.append("Escritos: pueden presentarse hasta las 15:00 del día hábil siguiente al vencimiento (art. 135 LEC). "
                      "En lo contencioso, agosto es inhábil según el art. 128.2 LJCA: compruébalo para tu caso.")
        if unidad != "dias":
            avisos.append("Plazo por meses: se cuenta de fecha a fecha y, si vence en día inhábil (agosto incluido), pasa al "
                          "siguiente hábil; si una ley procesal dice que agosto no se computa, ajústalo.")
        if tipo == "laboral" and not urgente:
            avisos.append("En despido, vacaciones, conflictos colectivos y demás modalidades del art. 43.4 LRJS, agosto y "
                          "del 24-dic al 6-ene son hábiles: repite con urgente=True.")
    if tipo == "civil":
        avisos.append("Cómputo civil: días naturales y no se excluyen los inhábiles (art. 5.2 CC).")
    regla = {"administrativo": "días hábiles (sin sábados, domingos ni festivos)" if not naturales else "días naturales",
             "procesal": "días hábiles procesales" + (" (urgente: agosto y Navidad hábiles)" if urgente else ""),
             "laboral": "días hábiles procesales laborales" + (" (modalidad del art. 43.4: agosto y Navidad hábiles)" if urgente else ""),
             "civil": "días naturales"}[tipo] if unidad == "dias" else "de fecha a fecha"
    # Las reglas de cómputo que aplica el código, comprobadas en el texto vigente de cada artículo (si una ya no está, el
    # resultado sale A REVISAR: la regla puede haber cambiado).
    fichas = [norma(cita, ley, art, reglas=reglas)[1] for cita, ley, art, reglas in _REGLAS_PLAZO[tipo]]
    return _con_normas({"tipo": tipo, "fecha_inicial": inicio.isoformat(), "empieza_a_contar": (inicio + timedelta(days=1)).isoformat(),
            "plazo": f"{cantidad} " + {"dias": ("día", "días"), "meses": ("mes", "meses"), "anios": ("año", "años")}[unidad][cantidad != 1], "regla": regla,
            "vence": vence.isoformat(), "vence_dia": _DIAS[vence.weekday()],
            **({"prorrogado": f"el plazo acababa el {prorroga[0].isoformat()} ({prorroga[1]}), inhábil: pasa al primer "
                              "hábil siguiente"} if prorroga else {}),
            "festivos_excluidos": [f"{d.isoformat()} {m}" for d, m in saltados if m not in _DIAS and "procesal" not in m][:40],
            **{f"excluidos_por_{'agosto' if 'agosto' in m else 'navidad'}": sum(1 for _, x in saltados if x == m)
               for m in {m for _, m in saltados if "procesal" in m}},
            "sabados_y_domingos_excluidos": sum(1 for _, m in saltados if m in _DIAS),
            **({"festivos_de": [{"anio": a, "fuente": u} for a, u in sorted(fuentes.items())]} if fuentes else {}),
            "avisos": avisos}, fichas)


def _meses_prorrateados(desde: date, hasta_excl: date) -> int:
    """Meses entre dos fechas, contando la fracción de mes como mes entero."""
    if hasta_excl <= desde:
        return 0
    m = (hasta_excl.year - desde.year) * 12 + hasta_excl.month - desde.month
    while m > 0 and _sumar_meses(desde, m) > hasta_excl:
        m -= 1
    return m + (1 if _sumar_meses(desde, m) < hasta_excl else 0)


_ET = f"{WEB}/buscar/act.php?id=BOE-A-2015-11430"


def indemnizacion_despido(fecha_inicio: str, fecha_fin: str, salario_diario: float = 0.0, salario_anual: float = 0.0,
                          tipo: str = "improcedente") -> dict:
    """tipo: improcedente, objetivo o fin_temporal. Salario bruto con pagas prorrateadas, diario o anual (/365)."""
    tipo = _sin_acentos(tipo.strip().lower()).replace(" ", "_")
    tipos = {"improcedente": (33, 720, "art. 56.1 ET", f"{_ET}#a56"),
             "objetivo": (20, 360, "art. 53.1.b) ET", f"{_ET}#a53"),
             "fin_temporal": (12, None, "art. 49.1.c) ET", f"{_ET}#a49")}
    if tipo not in tipos:
        raise ValueError("tipo: improcedente, objetivo o fin_temporal.")
    a, b = _fecha(fecha_inicio, "fecha_inicio"), _fecha(fecha_fin, "fecha_fin")
    if b < a:
        raise ValueError("fecha_fin es anterior a fecha_inicio.")
    if salario_diario <= 0 and salario_anual <= 0:
        raise ValueError("Indica salario_diario o salario_anual (bruto, con la parte de las pagas extra).")
    diario = salario_diario if salario_diario > 0 else salario_anual / 365
    por_anio, tope_dias, cita, url = tipos[tipo]
    # Los días por año y los topes, leídos del texto vigente de cada artículo (si cambian, se usan los nuevos).
    articulo_ = {"improcedente": "56", "objetivo": "53", "fin_temporal": "49"}[tipo]
    rx = {"improcedente": (r"equivalente a (\d+) dias de salario por ano de servicio", r"maximo de (\d+) mensualidades"),
          "objetivo": (r"indemnizacion de (\d+) dias por ano de servicio", r"maximo de (\d+) mensualidades"),
          "fin_temporal": (r"abonar (\d+) dias de salario por cada ano de servicio", None)}[tipo]
    p, ficha = norma(cita, "ET", articulo_, {"dias por ano": (rx[0], por_anio),
                                            **({"tope en mensualidades": (rx[1], tope_dias / 30)} if rx[1] else {})})
    por_anio = p["dias por ano"]
    tope_dias = p["tope en mensualidades"] * 30 if rx[1] else None
    fichas = [ficha]
    fin = b + timedelta(days=1)  # el día del despido cuenta
    corte = date(2012, 2, 12)
    if tipo == "improcedente" and a < corte:
        q, ficha_dt = norma("DT 11.ª ET (contratos anteriores al 12-02-2012)", "ET", "DT 11ª", {
            "dias antes de 2012": (r"razon de (\d+) dias de salario por ano de servicio por el tiempo de prestacion de "
                                   r"servicios anterior", 45),
            "dias despues de 2012": (r"razon de (\d+) dias de salario por ano de servicio por el tiempo de prestacion de "
                                     r"servicios posterior", 33),
            "tope en dias": (r"superior a (\d+) dias de salario", 720),
            "maximo en mensualidades": (r"superior a (\d+) mensualidades", 42)},
            reglas={"fecha de corte": r"12 de febrero de 2012"})
        fichas.append(ficha_dt)
        antes, despues = _meses_prorrateados(a, min(fin, corte)), _meses_prorrateados(max(a, corte), fin)
        dias_antes = q["dias antes de 2012"] * antes / 12
        dias_despues = q["dias despues de 2012"] * despues / 12
        bruto = dias_antes + dias_despues
        # el tope general, o lo devengado antes de 2012 si es más, sin pasar del máximo en mensualidades
        maximo = min(max(q["tope en dias"], dias_antes), q["maximo en mensualidades"] * 30)
        dias = min(bruto, maximo)
        detalle = [f"hasta el 11-02-2012: {antes} meses x {_num(q['dias antes de 2012'])} días/año = {dias_antes:.2f} días",
                   f"desde el 12-02-2012: {despues} meses x {_num(q['dias despues de 2012'])} días/año = {dias_despues:.2f} días",
                   f"tope: {maximo:.2f} días (DT 11.ª ET)"]
    else:
        meses = _meses_prorrateados(a, fin)
        bruto = por_anio * meses / 12
        dias = min(bruto, tope_dias) if tope_dias else bruto
        detalle = [f"{meses} meses x {_num(por_anio)} días/año = {bruto:.2f} días"] + (
            [f"tope: {_num(tope_dias)} días ({_num(tope_dias / 30)} mensualidades)"] if tope_dias else [])
    return _con_normas({
            "tipo": tipo, "antiguedad": f"{a.isoformat()} a {b.isoformat()}", "salario_diario": round(diario, 2),
            "dias_de_indemnizacion": round(dias, 2), "indemnizacion": round(dias * diario, 2),
            **({"topada": f"sin tope serían {bruto:.2f} días"} if dias < bruto else {}),
            "calculo": detalle,
            "avisos": ["Las fracciones de mes se cuentan como mes entero (criterio habitual de los tribunales al "
                       "'prorratear por meses'); compruébalo en casos frontera.",
                       "El salario diario es el bruto del último periodo, con el prorrateo de pagas extra; con salario_anual "
                       "se divide entre 365. Si el convenio mejora la indemnización, manda el convenio.",
                       "Orientativo: no incluye salarios de tramitación, vacaciones ni finiquito."]
                      + (["Tope en días de salario: cada mensualidad, 30 días (la DT 11.ª ET iguala 24 mensualidades a 720 "
                          "días). Hay quien lo calcula con el sueldo mensual real (salario anual / 12): sale algo más."]
                         if dias < bruto else [])
                      + (["Fin de contrato temporal: no hay indemnización en los formativos ni en el de sustitución "
                          "(art. 49.1.c ET)."] if tipo == "fin_temporal" else [])}, fichas)


def smi(anio: int) -> tuple[float, str, list[str]]:
    """El SMI mensual de un año, leído del real decreto que lo fija (art. 1). (euros/mes, id BOE, avisos)."""
    avisos = []
    for a in (anio, anio - 1):
        r = boe.buscar_legislacion(f"salario mínimo interprofesional para {a}", False, "estatal", 5)
        ident = next((x["id"] for x in r.get("resultados", [])
                      if f"salario minimo interprofesional para {a}" in _sin_acentos(x.get("titulo", "")).lower()), None)
        if ident:
            art = boe.articulo(ident, "1", 5000)
            m = re.search(r"([0-9][0-9 .  \xa0]{0,8}(?:,[0-9]{1,2})?)\s*euros\s*/\s*mes", art["texto"])
            if m:
                cifra = float(re.sub(r"[ .  \xa0]", "", m.group(1)).replace(",", "."))
                if a != anio:
                    avisos.append(f"Aún no consta en el BOE el SMI de {anio}: se usa el de {a}. Si se publica, comprueba "
                                  "desde cuándo surte efectos.")
                return cifra, ident, avisos
    raise FuenteError(f"No encuentro en el BOE el real decreto del SMI de {anio}.")


def embargo_salario(salario_neto_mensual: float, anio: int = 0) -> dict:
    """salario_neto_mensual: el líquido tras retenciones y cotizaciones. anio: el del SMI (por defecto, el actual)."""
    if salario_neto_mensual <= 0:
        raise ValueError("salario_neto_mensual: el líquido mensual tras retenciones y cotizaciones (art. 607.5 LEC).")
    anio = int(anio) or date.today().year
    s, ident, avisos = smi(anio)
    p, ficha = norma("art. 607 LEC", "LEC", "607", {
        "tramo 1": (r"primera cuantia adicional[^.]{0,200}?el (\d+) por 100", 30),
        "tramo 2": (r"tercer salario minimo interprofesional, el (\d+) por 100", 50),
        "tramo 3": (r"cuarto salario minimo interprofesional, el (\d+) por 100", 60),
        "tramo 4": (r"quinto salario minimo interprofesional, el (\d+) por 100", 75),
        "resto": (r"exceda de la anterior cuantia, el (\d+) por 100", 90)},
        reglas={"inembargable hasta el SMI": r"inembargable el salario[^.]{0,160}salario minimo interprofesional"})
    tramos = [(1, 2, p["tramo 1"]), (2, 3, p["tramo 2"]), (3, 4, p["tramo 3"]), (4, 5, p["tramo 4"]), (5, None, p["resto"])]
    detalle, total = [f"hasta {s:.2f} € (1 SMI): inembargable"], 0.0
    for desde, hasta, pct in tramos:
        lo, hi = desde * s, (hasta * s if hasta else float("inf"))
        parte = max(0.0, min(salario_neto_mensual, hi) - lo)
        if parte > 0:
            total += parte * pct / 100
            detalle.append(f"de {lo:.2f} a {min(salario_neto_mensual, hi):.2f} €: {pct} % de {parte:.2f} = {parte * pct / 100:.2f} €")
    ficha_smi = {"cita": f"SMI {anio}: art. 1 del real decreto que lo fija", "fuente": f"{WEB}/buscar/act.php?id={ident}#a1",
                 "comprobado": date.today().isoformat(), "estado": "leído en el BOE" + (f" ({avisos[0]})" if avisos else ""),
                 "fiable": True}
    return _con_normas({"anio": anio, "smi_mensual": s, "salario_neto": salario_neto_mensual, "embargable": round(total, 2),
            "queda_al_trabajador": round(salario_neto_mensual - total, 2), "calculo": detalle,
            "avisos": avisos + ["Se acumulan todas las percepciones del ejecutado (y las del cónyuge en gananciales) para "
                                "descontar una sola vez lo inembargable (art. 607.3 LEC).",
                                "Por cargas familiares, el Letrado de la Administración de Justicia puede rebajar los "
                                "porcentajes entre un 10 y un 15 % (art. 607.4 LEC): no se aplica aquí.",
                                "Mes con paga extraordinaria: hay criterios distintos sobre el mínimo inembargable de ese "
                                "mes; confírmalo con el órgano que embarga."]}, [ficha, ficha_smi])


def recargo_extemporaneo(importe: float, fin_plazo: str, fecha_presentacion: str, interes_demora: float = 0.0) -> dict:
    """importe: cuota a ingresar. Pasados los meses del art. 27, intereses de demora con el tipo de cada año leído del BOE
    (interes_demora: otro tipo, si lo quieres forzar)."""
    if importe <= 0:
        raise ValueError("importe: la cuota a ingresar de la autoliquidación (sin sanciones ni intereses).")
    fin, pres = _fecha(fin_plazo, "fin_plazo"), _fecha(fecha_presentacion, "fecha_presentacion")
    if pres <= fin:
        raise ValueError("La presentación es dentro de plazo: no hay recargo.")
    meses = 0
    while meses < 400 and _sumar_meses(fin, meses + 1) < pres:
        meses += 1
    p, ficha = norma("art. 27 LGT", "LGT", "27", {
        "recargo base": (r"igual al (\d+) por 100 mas otro", 1),
        "por mes completo": (r"otro (\d+) por 100 adicional por cada mes completo", 1),
        "meses hasta el recargo fijo": (r"transcurridos (\d+) meses desde el termino del plazo", 12),
        "recargo fijo": (r"el recargo sera del (\d+) por 100 y excluira", 15),
        "reduccion": (r"se reducira en el (\d+) por 100", 25)})
    base, mes_pct, tope_meses, fijo, red_ = (p["recargo base"], p["por mes completo"], int(p["meses hasta el recargo fijo"]),
                                             p["recargo fijo"], p["reduccion"])
    avisos = ["Recargo sin requerimiento previo; con requerimiento no se aplica este artículo (habría sanción).",
              "Meses completos contados de fecha a fecha desde el fin del plazo; en casos frontera, compruébalo.",
              f"Se reduce un {_num(red_)} % si se ingresa todo (deuda y recargo reducido) en plazo (art. 27.5 LGT)."]
    if meses < tope_meses:
        pct, intereses, dias = base + mes_pct * meses, 0.0, 0
        calculo = [f"{meses} {'mes completo' if meses == 1 else 'meses completos'} de retraso: {_num(base)} % + "
                   f"{_num(mes_pct * meses)} % = {_num(pct)} %"]
    else:
        pct = fijo
        desde_int = _sumar_meses(fin, tope_meses) + timedelta(days=1)
        dias = (pres - desde_int).days
        calculo = [f"más de {tope_meses} meses de retraso: {_num(fijo)} % e intereses de demora desde "
                   f"{desde_int.isoformat()} hasta la presentación ({dias} días)"]
        fichas_int = []
        if interes_demora > 0:  # el tipo que pasa el usuario manda
            intereses = _intereses_dia_a_dia(importe, desde_int, pres, lambda _a: interes_demora)
            calculo.append(f"intereses al {interes_demora} % (tipo indicado): {intereses:.2f} €")
        else:  # el de cada año, leído de la Ley de Presupuestos
            try:
                intereses, tramos, fichas_int, av = _intereses_por_anios(importe, desde_int, pres, "demora")
                calculo += tramos
                avisos += av
            except FuenteError as e:
                intereses = 0.0
                avisos.insert(0, f"Faltan los intereses de demora: no se pudo leer el tipo en el BOE ({str(e)[:80]}); "
                                 "pasa interes_demora.")
    recargo = importe * pct / 100
    r = {"meses_completos": meses, "porcentaje": pct, "recargo": round(recargo, 2),
         "recargo_reducido": round(recargo * (1 - red_ / 100), 2),
         **({"dias_de_intereses": dias, "intereses_de_demora": round(intereses, 2)} if meses >= tope_meses else {}),
         "calculo": calculo, "avisos": avisos}
    return _con_normas(r, [ficha] + (fichas_int if meses >= tope_meses else []))


# ---------- Tipos de interés (Ley de Presupuestos de cada año) ----------
_TIPOS: dict[int, tuple[float, dict]] = {}


def tipos_interes(anio: int) -> dict:
    """Interés legal del dinero y de demora (art. 26.6 LGT) de un año, leídos de la Ley de Presupuestos que lo fija. Si
    ese año no tuvo presupuestos (prórroga), los de la última aprobada, avisando."""
    if anio in _TIPOS and time.monotonic() - _TIPOS[anio][0] < 6 * 3600:
        return _TIPOS[anio][1]
    r = boe.buscar_legislacion("Presupuestos Generales del Estado para el año", False, "estatal", 25)
    leyes = sorted({(int(m.group(1)), x["id"]) for x in r.get("resultados", [])
                    if (m := re.search(r"presupuestos generales del estado para el ano ([0-9]{4})",
                                       _sin_acentos(x.get("titulo", "")).lower()))}, reverse=True)
    elegida = next(((a, i) for a, i in leyes if a <= anio), None)
    if not elegida:
        raise FuenteError(f"No encuentro en el BOE la Ley de Presupuestos aplicable a {anio}.")
    a_ley, ident = elegida
    pasajes_ = boe.leer_boe(ident, buscar_en="interés legal del dinero").get("pasajes", []) + \
        boe.leer_boe(ident, buscar_en="interés de demora").get("pasajes", [])
    llano = " ".join(_llano_cifras(p["texto"]) for p in pasajes_)
    legal = re.search(r"interes legal del dinero[^.]{0,160}?([0-9]{1,2},[0-9]{1,4}) por (?:cien|100)", llano)
    demora = re.search(r"interes de demora.{0,320}?([0-9]{1,2},[0-9]{1,4}) por (?:cien|100)", llano)
    if not (legal and demora):
        raise FuenteError(f"No reconozco los tipos de interés en la Ley de Presupuestos de {a_ley} ({ident}): compruébalos.")
    d = {"anio": anio, "legal": float(legal.group(1).replace(",", ".")), "demora": float(demora.group(1).replace(",", ".")),
         "ficha": {"cita": f"Ley de Presupuestos Generales del Estado para {a_ley} (tipos de interés)",
                   "fuente": f"{WEB}/buscar/act.php?id={ident}", "comprobado": date.today().isoformat(),
                   "estado": "comprobado en el BOE" if a_ley == anio else
                   f"{anio} sin Ley de Presupuestos propia en el BOE: se aplican los tipos de la de {a_ley} (prórroga, "
                   "art. 134.4 de la Constitución); compruébalo con el tipo que publique la AEAT", "fiable": True}}
    _TIPOS[anio] = (time.monotonic(), d)
    return d


def _intereses_dia_a_dia(importe: float, desde: date, hasta_excl: date, tipo_de_anio) -> float:
    total, d = 0.0, desde
    while d < hasta_excl:  # cada día, entre los días de su año (365 o 366)
        total += importe * tipo_de_anio(d.year) / 100 / (366 if calendar.isleap(d.year) else 365)
        d += timedelta(days=1)
    return total


def _intereses_por_anios(importe: float, desde: date, hasta_excl: date, clase: str) -> tuple[float, list, list, list]:
    """(intereses, detalle por año, fichas, avisos). clase: legal, demora o procesal (legal + los puntos del art. 576 LEC)."""
    if (hasta_excl - desde).days > 366 * 30:
        raise ValueError("Periodo demasiado largo (más de 30 años).")
    puntos, fichas = 0.0, []
    if clase == "procesal":
        p, f = norma("art. 576.1 LEC (mora procesal)", "LEC", "576", {"puntos": (r"incrementado en (\d+) puntos", 2)})
        puntos, fichas = p["puntos"], [f]
    tipos = {a: tipos_interes(a) for a in range(desde.year, (hasta_excl - timedelta(days=1)).year + 1)}
    clave = "demora" if clase == "demora" else "legal"
    total, detalle = 0.0, []
    for a, t in tipos.items():
        ini, fin = max(desde, date(a, 1, 1)), min(hasta_excl, date(a + 1, 1, 1))
        parte = _intereses_dia_a_dia(importe, ini, fin, lambda _a, t=t: t[clave] + puntos)
        total += parte
        detalle.append(f"{a}: {(fin - ini).days} días al {_num(t[clave] + puntos)} % = {parte:.2f} €")
    fichas += list({t["ficha"]["fuente"] + t["ficha"]["estado"]: t["ficha"] for t in tipos.values()}.values())
    return total, detalle, fichas, []


def intereses(importe: float, desde: str, hasta: str, tipo: str = "legal") -> dict:
    """tipo: legal (art. 1108 CC), demora (art. 26 LGT) o procesal (art. 576 LEC). Del día 'desde' al anterior a 'hasta'."""
    tipo = _sin_acentos(tipo.strip().lower()).replace(" ", "_")
    tipo = {"mora_procesal": "procesal", "legal": "legal", "demora": "demora", "procesal": "procesal"}.get(tipo, "")
    if not tipo:
        raise ValueError("tipo: legal (art. 1108 CC), demora (art. 26 LGT) o procesal (art. 576 LEC: legal + 2 puntos).")
    if importe <= 0:
        raise ValueError("importe: la cantidad sobre la que se calculan los intereses.")
    d0, d1 = _fecha(desde, "desde"), _fecha(hasta, "hasta")
    if d1 <= d0:
        raise ValueError("'hasta' debe ser posterior a 'desde'.")
    total, detalle, fichas, avisos = _intereses_por_anios(importe, d0, d1, tipo)
    r = {"tipo": tipo, "importe": importe, "desde": d0.isoformat(), "hasta": d1.isoformat(), "dias": (d1 - d0).days,
         "intereses": round(total, 2), "calculo": detalle,
         "avisos": avisos + ["Interés simple, día a día (365 o 366 días según el año), del día 'desde' al anterior a "
                             "'hasta'. Si un contrato o una ley fijan otro interés, manda ese."]}
    return _con_normas(r, fichas)


# ---------- Tributario: plazos de pago y recargos del periodo ejecutivo ----------
def _habil(d: date, comunidad: str) -> date:
    """El primer día hábil desde d (sin sábados, domingos ni festivos nacionales y, con comunidad, autonómicos)."""
    for _ in range(15):
        if d.weekday() < 5 and d not in festivos(d.year, comunidad)[0]:
            return d
        d += timedelta(days=1)
    return d


def plazo_pago(fecha_notificacion: str, periodo: str = "voluntario", comunidad: str = "") -> dict:
    """periodo: voluntario (liquidación notificada, art. 62.2 LGT) o apremio (providencia, art. 62.5 LGT)."""
    periodo = _sin_acentos(periodo.strip().lower())
    if periodo not in ("voluntario", "apremio"):
        raise ValueError("periodo: voluntario (liquidación notificada, art. 62.2 LGT) o apremio (providencia, art. 62.5).")
    f = _fecha(fecha_notificacion, "fecha_notificacion")
    acto = "liquidacion" if periodo == "voluntario" else "providencia"
    mes1, mes2 = ("del mes posterior", "del segundo mes posterior") if periodo == "voluntario" else ("de dicho mes", "del mes siguiente")
    p, ficha = norma(f"art. 62.{'2' if periodo == 'voluntario' else '5'} LGT", "LGT", "62", {
        "corte": (rf"notificacion de la {acto} se realiza entre los dias 1 y (\d+) de cada mes", 15),
        "dia primera quincena": (rf"{acto} se realiza entre los dias 1 y \d+ de cada mes, desde la fecha de recepcion de la "
                                 rf"notificacion hasta el dia (\d+) {mes1}", 20),
        "dia segunda quincena": (rf"{acto} se realiza entre los dias \d+ y ultimo de cada mes, desde la fecha de recepcion de "
                                 rf"la notificacion hasta el dia (\d+) {mes2}", 5)})
    corte, dia1, dia2 = int(p["corte"]), int(p["dia primera quincena"]), int(p["dia segunda quincena"])
    salto = (1, 2) if periodo == "voluntario" else (0, 1)
    meses, dia = (salto[0], dia1) if f.day <= corte else (salto[1], dia2)
    nominal = _sumar_meses(date(f.year, f.month, 1), meses).replace(day=dia)
    vence = _habil(nominal, comunidad)
    r = {"periodo": periodo, "notificacion": f.isoformat(), "vence": vence.isoformat(), "vence_dia": _DIAS[vence.weekday()],
         **({"corrido": f"el día {dia} cae en inhábil: pasa al siguiente hábil"} if vence != nominal else {}),
         "calculo": [f"notificada el día {f.day} ({'1 a ' + str(corte) if f.day <= corte else str(corte + 1) + ' a fin de mes'}): "
                     f"hasta el día {dia} {mes1 if f.day <= corte else mes2}"],
         "avisos": ["Sin comunidad, solo se corren los festivos nacionales; con comunidad, también los autonómicos (los "
                    "locales no). Las deudas de notificación colectiva tienen su propio plazo (art. 62.3 LGT)."]}
    return _con_normas(r, [ficha])


def recargos_ejecutivos(importe: float) -> dict:
    """importe: la deuda no ingresada en periodo voluntario. Da los tres recargos y cuándo se aplica cada uno."""
    if importe <= 0:
        raise ValueError("importe: la deuda no ingresada en periodo voluntario.")
    p, ficha = norma("art. 28 LGT", "LGT", "28", {
        "ejecutivo": (r"recargo ejecutivo sera del (\d+) por 100", 5),
        "apremio reducido": (r"recargo de apremio reducido sera del (\d+) por 100", 10),
        "apremio ordinario": (r"recargo de apremio ordinario sera del (\d+) por 100", 20)})
    r = {"importe": importe, "recargos": [
        {"recargo": "ejecutivo", "porcentaje": p["ejecutivo"], "importe": round(importe * p["ejecutivo"] / 100, 2),
         "cuando": "se paga toda la deuda antes de que notifiquen la providencia de apremio; sin intereses de demora"},
        {"recargo": "apremio reducido", "porcentaje": p["apremio reducido"],
         "importe": round(importe * p["apremio reducido"] / 100, 2),
         "cuando": "se paga la deuda y el recargo dentro del plazo de la providencia (art. 62.5); sin intereses"},
        {"recargo": "apremio ordinario", "porcentaje": p["apremio ordinario"],
         "importe": round(importe * p["apremio ordinario"] / 100, 2),
         "cuando": "en los demás casos; compatible con intereses de demora (calculadora 'intereses', tipo demora)"}],
         "avisos": ["Son incompatibles entre sí y se calculan sobre toda la deuda no ingresada en voluntaria (art. 28.1 LGT)."]}
    return _con_normas(r, [ficha])


def prorrata_iva(operaciones_con_derecho: float, operaciones_totales: float) -> dict:
    """Importes anuales: operaciones que dan derecho a deducir y total de operaciones (art. 104 LIVA)."""
    if operaciones_totales <= 0 or not 0 <= operaciones_con_derecho <= operaciones_totales:
        raise ValueError("Importes anuales: operaciones con derecho a deducción y totales (las primeras no pueden superar a las segundas).")
    _p, ficha = norma("art. 104 LIVA (prorrata general)", "LIVA", "104",
                      reglas={"redondeo a la unidad superior": r"se redondeara en la unidad superior"})
    exacta = operaciones_con_derecho / operaciones_totales * 100
    r = {"porcentaje_exacto": round(exacta, 4), "prorrata": math.ceil(round(exacta, 6)),
         "calculo": [f"{operaciones_con_derecho:.2f} / {operaciones_totales:.2f} x 100 = {exacta:.4f} %, redondeado a la "
                     "unidad superior"],
         "avisos": ["En el numerador y el denominador no entran las operaciones del art. 104.Tres LIVA (entregas de "
                    "inmovilizado, operaciones financieras accesorias, autoconsumos...). Si los sectores son "
                    "diferenciados o hay prorrata especial (art. 103), el cálculo es otro."]}
    return _con_normas(r, [ficha])


def costas_limite(cuantia: float = 0.0, inestimable: bool = False, litigantes: int = 1) -> dict:
    """Tope de las costas del art. 394.3 LEC: un tercio de la cuantía por litigante (inestimable: el valor que fije la LEC vigente)."""
    p, ficha = norma("art. 394.3 LEC", "LEC", "394", {"valor inestimables": (r"inestimables se valoraran en (\d+) euros", 18000)},
                     reglas={"tercera parte de la cuantia": r"no exceda de la tercera parte de la cuantia del proceso"})
    base = p["valor inestimables"] if inestimable else cuantia
    if base <= 0:
        raise ValueError("cuantia: la del proceso (o inestimable=True si no tiene cuantía determinada).")
    r = {"cuantia_considerada": base, "limite_por_litigante": round(base / 3, 2),
         "litigantes_con_derecho": int(litigantes), "limite_total": round(base / 3 * max(1, int(litigantes)), 2),
         "calculo": [f"un tercio de {base:.2f} € por cada litigante que obtuvo el pronunciamiento"],
         "avisos": ["Solo cuando la condena en costas es por vencimiento (art. 394.1) y afecta a los honorarios de los "
                    "profesionales no sujetos a arancel; no aplica si se declara temeridad. El límite no es la cuantía a "
                    "pagar: los honorarios se fijan por sus criterios y luego se recortan a este tope."]}
    return _con_normas(r, [ficha])


# ---------- Alquiler: actualización de la renta (art. 18 LAU e IRAV del INE) ----------
_IRAV = "https://servicios.ine.es/wstempus/js/ES/DATOS_SERIE/IRAV1"


def irav(fecha: date, mes_indice: str = "") -> tuple[float, str, list[str]]:
    """Variación anual del IRAV que vale en la fecha (art. 18 LAU: el último publicado): (porcentaje, AAAA-MM, avisos).
    El INE no da la fecha de publicación en su API y lo publica hacia mediados del mes siguiente: sin mes_indice se toma
    el último que con seguridad ya estaba publicado (el del mes anterior desde el día 15; antes, el de dos meses atrás)."""
    from red import json_
    datos = json_(_IRAV, {"nult": 36})
    serie = {(int(d["Anyo"]), int(d["FK_Periodo"])): float(d["Valor"]) for d in (datos or {}).get("Data", [])
             if isinstance(d, dict) and str(d.get("Anyo", "")).isdigit() and 1 <= int(d.get("FK_Periodo", 0)) <= 12
             and isinstance(d.get("Valor"), (int, float))}
    if not serie:
        raise FuenteError("El INE no devolvió la serie del IRAV; reintenta o míralo en ine.es.")
    if mes_indice.strip():
        m_ = re.fullmatch(r"(\d{4})-(\d{1,2})", mes_indice.strip())
        clave = (int(m_.group(1)), int(m_.group(2))) if m_ else None
        if not clave or clave >= (fecha.year, fecha.month):
            raise ValueError("mes_indice: 'AAAA-MM', un mes anterior al de la actualización.")
        if clave not in serie:
            raise FuenteError(f"El INE no tiene IRAV de {mes_indice} en los últimos 36 meses.")
        return serie[clave], f"{clave[0]}-{clave[1]:02d}", []
    atras = 1 if fecha.day >= 15 else 2
    limite = (fecha.year, fecha.month - atras) if fecha.month > atras else (fecha.year - 1, fecha.month - atras + 12)
    previos = [k for k in serie if k <= limite]
    if not previos:
        raise FuenteError("No hay IRAV publicado para esa fecha en la serie del INE (últimos 36 meses).")
    a, m = max(previos)
    avisos = [f"Se toma el IRAV de {a}-{m:02d}, el último que con seguridad estaba publicado el {fecha.isoformat()} (el INE "
              "lo publica hacia mediados del mes siguiente). Si ese día ya estaba publicado el siguiente, repite con "
              "mes_indice='AAAA-MM'."]
    if (a, m) < limite:
        avisos.append(f"El último IRAV que da el INE es de {a}-{m:02d}: para esta fecha puede faltar uno posterior.")
    return serie[(a, m)], f"{a}-{m:02d}", avisos


# Límite extraordinario de la DF 6.ª del RDL 29/2026: anualidades cumplidas entre su entrada en vigor y el 31-dic-2027.
_LIMITE_RENTA = ("BOE-A-2026-20823", date(2026, 10, 8), date(2027, 12, 31))


def _limite_extraordinario(f: date) -> tuple[float, dict] | None:
    """Tope (porcentaje) y ficha de la DF 6.ª del RDL 29/2026 si la actualización cae en su periodo; None si no.
    El tope se lee del BOE; si no se puede leer, se aplica el conocido (2 %) y la ficha sale como no fiable."""
    ident, desde, hasta = _LIMITE_RENTA
    if not desde <= f <= hasta:
        return None
    cita = "DF 6.ª del RDL 29/2026 (límite extraordinario de la actualización)"
    try:
        clave = ("BOE", ident)
        if clave not in _LEIDOS or time.monotonic() - _LEIDOS[clave][0] >= 6 * 3600:
            _LEIDOS[clave] = (time.monotonic(), boe.leer_boe(ident, buscar_en="nuevo pacto entre las partes"))
        doc = _LEIDOS[clave][1]
        llano = _llano_cifras(" ".join(p.get("texto", "") for p in doc.get("pasajes", [])))
        m = re.search(r"en ausencia de este nuevo pacto entre las partes, el incremento de la renta a aplicar no podra ser "
                      r"superior al ([0-9]+(?:[.,][0-9]+)?) (?:por 100|%)", llano)
        motivo = None if m else "no reconozco el límite en el texto publicado"
    except (FuenteError, ValueError) as e:
        motivo = f"no se pudo leer en el BOE ahora ({str(e)[:90]})"
    if motivo:
        return 2.0, {"cita": cita, "estado": f"{motivo}: se aplica el 2 % conocido; compruébalo", "fiable": False}
    from relaciones import estado_decreto_ley
    rdl = estado_decreto_ley(ident)
    ficha = {"cita": cita, "fuente": doc["fuente"], "comprobado": date.today().isoformat(),
             "estado": "comprobado en el texto publicado", "fiable": True,
             **({"decreto_ley": rdl["estado"]} if rdl else {})}
    if rdl and rdl["convalidado"] is not True:
        ficha["atencion"] = [f"el límite lo dio el {rdl['norma']}, {rdl['estado']}"]
    return float(m.group(1).replace(",", ".")), ficha


def actualizacion_renta(pacto: str, renta: float = 0.0, fecha_actualizacion: str = "", uso: str = "vivienda",
                        porcentaje_pactado: float = 0.0, mes_indice: str = "",
                        supera_indice_referencia: bool = False) -> dict:
    """pacto (lo que dice el contrato): ninguno (sin cláusula), sin_indice (cláusula sin índice: IRAV) o porcentaje (el
    índice pactado, p. ej. el IPC, en porcentaje_pactado). renta: la mensual (sin ella, solo el porcentaje).
    fecha_actualizacion: sin ella, hoy. uso: vivienda (art. 18 LAU) u otro (local: lo pactado). mes_indice: 'AAAA-MM'.
    supera_indice_referencia: true si la renta supera el límite del sistema de índices de precios de referencia (entre
    el 8-oct-2026 y el 31-dic-2027 no procede ningún incremento, DF 6.ª RDL 29/2026)."""
    if renta < 0:
        raise ValueError("renta: la mensual vigente (o nada, para obtener solo el porcentaje).")
    if not isinstance(supera_indice_referencia, bool):
        raise ValueError("supera_indice_referencia: true o false (sin comillas).")
    uso = _sin_acentos(uso.strip().lower())
    pacto = _sin_acentos(pacto.strip().lower()).replace(" ", "_")
    if pacto not in ("ninguno", "sin_indice", "porcentaje"):
        raise ValueError("pacto: ninguno, sin_indice o porcentaje (con porcentaje_pactado).")
    f = _fecha(fecha_actualizacion, "fecha_actualizacion") if fecha_actualizacion.strip() else date.today()
    fichas, avisos = [], []
    if uso != "vivienda":
        if pacto != "porcentaje":
            raise ValueError("En un arrendamiento de uso distinto (local) la renta se actualiza según lo pactado: indica "
                             "pacto='porcentaje' y el porcentaje del índice pactado (p. ej. el IPC).")
        pct = porcentaje_pactado
        calculo = [f"uso distinto de vivienda: lo pactado, {_num(pct)} %"]
        avisos.append("Arrendamiento para uso distinto del de vivienda: rige lo pactado (art. 4.3 LAU); el tope del IRAV es "
                      "de la vivienda.")
    else:
        _p, ficha = norma("art. 18 LAU", "LAU", "18", reglas={
            "sin pacto no hay actualización": r"en defecto de pacto expreso, no se aplicara actualizacion",
            "pacto sin índice: IRAV": r"no detalle el indice o metodologia de referencia, la renta se actualizara",
            "tope del IRAV": r"no podra exceder del resultado de aplicar la variacion porcentual"})
        fichas.append(ficha)
        if pacto == "ninguno":
            r = {"porcentaje_aplicado": 0.0, **({"renta_actual": renta, "renta_actualizada": renta} if renta else {}),
                 "calculo": ["sin pacto expreso de actualización no se actualiza la renta (art. 18.1 LAU)"], "avisos": avisos}
            return _con_normas(r, fichas)
        tope, mes, av = irav(f, mes_indice)
        avisos += av
        fichas.append({"cita": f"IRAV del INE ({mes}, variación anual)", "fuente": f"{_IRAV}?nult=36",
                       "comprobado": date.today().isoformat(), "estado": f"leído en el INE: {_num(tope)} %", "fiable": True})
        if pacto == "sin_indice":
            pct = tope
            calculo = [f"cláusula sin índice: IRAV de {mes}, {_num(tope)} %"]
        else:
            pct = min(porcentaje_pactado, tope)
            calculo = [f"índice pactado {_num(porcentaje_pactado)} %, con el tope del IRAV de {mes} ({_num(tope)} %): "
                       f"{_num(pct)} %"]
        if (extra := _limite_extraordinario(f)):
            limite, ficha_extra = extra
            fichas.append(ficha_extra)
            if supera_indice_referencia:
                pct = 0.0
                calculo.append("la renta supera el límite del sistema de índices de precios de referencia: no procede "
                               "incremento alguno (DF 6.ª.a RDL 29/2026)")
            elif pct > limite:
                pct = limite
                calculo.append(f"límite extraordinario: sin nuevo pacto entre las partes, no más del {_num(limite)} % "
                               "(DF 6.ª.b RDL 29/2026): " + f"{_num(pct)} %")
            avisos.append("Entre el 8-oct-2026 y el 31-dic-2027 rige el límite extraordinario de la DF 6.ª del RDL 29/2026: "
                          "si la renta supera el índice de precios de referencia, no hay incremento (indica "
                          "supera_indice_referencia=true); si no, el que pacten de nuevo las partes y, sin nuevo pacto, "
                          f"no más del {_num(limite)} %.")
        elif supera_indice_referencia:
            avisos.append("supera_indice_referencia no se aplica en esta fecha: el límite extraordinario de la DF 6.ª del "
                          "RDL 29/2026 solo rige entre el 8-oct-2026 y el 31-dic-2027.")
        avisos.append("Para contratos anteriores a la redacción vigente del art. 18 LAU, mira su régimen transitorio.")
    nueva = round(renta * (1 + pct / 100), 2)
    r = {"porcentaje_aplicado": round(pct, 4), "calculo": calculo,
         **({"renta_actual": renta, "renta_actualizada": nueva, "incremento": round(nueva - renta, 2)} if renta else {}),
         "avisos": avisos + ["La renta actualizada se exige desde el mes siguiente a la notificación por escrito con el "
                             "porcentaje aplicado (art. 18.2 LAU)."]}
    return _con_normas(r, fichas)


# ---------- Tanteo y retracto: plazos de caducidad (art. 25 LAU y art. 1524 CC) ----------
_RETRACTO = {  # tipo -> (cita, ley, artículo, regex de los días, días conocidos, desde cuándo se cuenta)
    "tanteo_arrendatario": ("art. 25.2 LAU (tanteo del arrendatario)", "LAU", "25",
                            r"tanteo sobre la finca arrendada en 1 plazo de (\d+) dias naturales", 30,
                            "desde el día siguiente a la notificación fehaciente de la decisión de vender, el precio y las "
                            "condiciones esenciales"),
    "retracto_arrendatario": ("art. 25.3 LAU (retracto del arrendatario)", "LAU", "25",
                              r"el derecho de retracto caducara a los (\d+) dias naturales", 30,
                              "desde el día siguiente a la notificación que el comprador debe hacer de la compraventa "
                              "mediante entrega de copia de la escritura"),
    "retracto_legal": ("art. 1524 CC (retracto legal: comuneros, colindantes)", "CC", "1524",
                       r"retracto legal sino dentro de (\d+) dias", 9,
                       "desde la inscripción en el Registro y, en su defecto, desde que el retrayente tuvo conocimiento "
                       "de la venta"),
}


def plazo_retracto(tipo: str, fecha: str) -> dict:
    """tipo: tanteo_arrendatario, retracto_arrendatario (vivienda; el local de negocio, art. 31 LAU, remite al 25) o
    retracto_legal (comuneros y colindantes, arts. 1522 y 1523 CC). fecha: la de la notificación, inscripción o
    conocimiento de la que parte el plazo."""
    tipo = _sin_acentos(tipo.strip().lower()).replace(" ", "_")
    if tipo not in _RETRACTO:
        raise ValueError("tipo: " + ", ".join(_RETRACTO) + ".")
    cita, ley, art, rx, conocido, desde = _RETRACTO[tipo]
    inicio = _fecha(fecha, "fecha")
    v, ficha = norma(cita, ley, art, valores={"días": (rx, conocido)})
    _c, ficha_cc = norma("art. 5 Código Civil", "CC", "5", reglas={"no se excluyen los inhábiles": r"no se excluyen los dias inhabiles"})
    dias = int(v["días"])
    vence = inicio + timedelta(days=dias)
    avisos = ["Plazo de CADUCIDAD en días naturales, sin excluir inhábiles (art. 5 CC): no se interrumpe. No lo apures: "
              "si el último día es inhábil, que valga presentar al día siguiente depende de la doctrina aplicable; "
              "compruébalo.",
              f"Se cuenta {desde}."]
    if tipo == "retracto_arrendatario":
        avisos.append("Si no hubo notificación del tanteo, o el precio o las condiciones de la venta son más ventajosos que "
                      "lo notificado, el retracto procede igualmente (art. 25.3 LAU). Mira también las renuncias pactadas "
                      "(art. 25.8) y las ventas conjuntas de todo el edificio (art. 25.7).")
    if tipo == "retracto_legal":
        avisos.append("Si la finca no se inscribe, el plazo corre desde el conocimiento de la venta: la prueba de esa fecha "
                      "es lo decisivo. Prelación entre retractos: art. 1524 párrafo 2 CC y art. 25.4 LAU.")
    return _con_normas({"tipo": tipo, "fecha_inicial": inicio.isoformat(),
                        "empieza_a_contar": (inicio + timedelta(days=1)).isoformat(), "plazo": f"{dias} días naturales",
                        "vence": vence.isoformat(), "vence_dia": _DIAS[vence.weekday()], "avisos": avisos}, [ficha, ficha_cc])


# ---------- Propiedad horizontal: mayorías del art. 17 LPH ----------
_TERCIO = r"1 tercio de los integrantes de la comunidad que representen, a su vez, 1 tercio de las cuotas"
_MAYORIA = r"mayoria de los propietarios, que, a su vez, representen la mayoria de las cuotas"
_SIMPLE = r"mayoria simple de los propietarios, que, a su vez, representen la mayoria simple de las cuotas"
_QUINTOS = r"3 quintas partes del total de los propietarios"
_ACUERDOS_LPH = {  # acuerdo -> (apartado, mayoría, regla del texto, ¿cuentan los ausentes del art. 17.8?)
    "telecomunicaciones_renovables": ("17.1", "tercio", _TERCIO, False),
    "accesibilidad_ascensor": ("17.2", "mayoria", _MAYORIA, True),
    "eficiencia_energetica": ("17.2 (párrafo tercero)", "simple", _SIMPLE, True),
    "servicios_comunes_porteria": ("17.3", "tres_quintos", _QUINTOS, True),
    "arrendamiento_elementos_comunes": ("17.3", "tres_quintos", _QUINTOS, True),
    "mejoras_no_exigibles": ("17.4", "tres_quintos", _QUINTOS, True),
    "division_agregacion_estructura": ("17.4 (párrafo tercero)", "tres_quintos", _QUINTOS, True),
    "viviendas_turisticas": ("17.12", "tres_quintos", _QUINTOS, True),
    "titulo_o_estatutos": ("17.6", "unanimidad", r"unanimidad del total de los propietarios", True),
    "ordinario": ("17.7", "mayoria", r"mayoria del total de los propietarios que, a su vez, representen la mayoria de "
                                      r"las cuotas", True),
}


def mayoria_lph(acuerdo: str, propietarios: int, favor_propietarios: int, favor_cuotas: float,
                cuotas_total: float = 100.0, contra_propietarios: int = 0, contra_cuotas: float = 0.0,
                ausentes_propietarios: int = 0, ausentes_cuotas: float = 0.0, segunda_convocatoria: bool = False,
                presentes_propietarios: int = 0, presentes_cuotas: float = 0.0, privativo: bool = False) -> dict:
    """acuerdo: telecomunicaciones_renovables, accesibilidad_ascensor, eficiencia_energetica, servicios_comunes_porteria
    (portería, conserjería, vigilancia u otros servicios comunes), arrendamiento_elementos_comunes, mejoras_no_exigibles, division_agregacion_estructura, viviendas_turisticas,
    titulo_o_estatutos u ordinario. Votos en número de propietarios y en cuotas (sobre cuotas_total). ausentes_*: los
    citados que no fueron (art. 17.8). segunda_convocatoria (solo ordinario) con presentes_*. privativo: obra para uso
    privativo (sin ausentes)."""
    acuerdo = _sin_acentos(acuerdo.strip().lower()).replace(" ", "_")
    if acuerdo not in _ACUERDOS_LPH:
        raise ValueError("acuerdo: " + ", ".join(_ACUERDOS_LPH) + ".")
    apartado, clase, regla, cuentan_ausentes = _ACUERDOS_LPH[acuerdo]
    propietarios = int(propietarios)
    p = {"favor": int(favor_propietarios), "contra": int(contra_propietarios), "ausentes": int(ausentes_propietarios),
         "presentes": int(presentes_propietarios)}
    c = {"favor": float(favor_cuotas), "contra": float(contra_cuotas), "ausentes": float(ausentes_cuotas),
         "presentes": float(presentes_cuotas)}
    if propietarios < 1 or cuotas_total <= 0 or min(p.values()) < 0 or min(c.values()) < 0:
        raise ValueError("propietarios y cuotas_total positivos; votos y cuotas, sin negativos.")
    if p["favor"] + p["contra"] + p["ausentes"] > propietarios or c["favor"] + c["contra"] + c["ausentes"] > cuotas_total + 1e-9:
        raise ValueError("A favor, en contra y ausentes no pueden sumar más que el total (propietarios o cuotas).")
    if segunda_convocatoria and acuerdo != "ordinario":
        raise ValueError("La segunda convocatoria con mayoría de asistentes es solo para los acuerdos ordinarios (art. "
                         "17.7); las mayorías reforzadas se cuentan sobre el total también en segunda convocatoria.")
    reglas = {f"mayoría del art. {apartado}": regla,
              "ausentes que no se oponen en 30 días (art. 17.8)": r"computaran como votos favorables los de aquellos "
                                                                  r"propietarios ausentes"}
    if segunda_convocatoria:
        reglas["segunda convocatoria (art. 17.7)"] = (r"mayoria de los asistentes, siempre que esta represente, a su "
                                                      r"vez, mas de la mitad del valor de las cuotas de los presentes")
    _v, ficha = norma(f"art. {apartado} LPH", "LPH", "17", reglas=reglas)
    avisos = []

    def cumple(fp: float, fc: float) -> bool:
        if segunda_convocatoria:
            return fp > p["presentes"] / 2 and fc > c["presentes"] / 2
        def llega(num: int, den: int, estricto: bool = False) -> bool:  # fracción del total, sin errores de coma flotante
            ok = lambda v, t: v * den > num * t + 1e-9 if estricto else v * den >= num * t - 1e-9
            return ok(fp, propietarios) and ok(fc, cuotas_total)
        return {"tercio": llega(1, 3), "mayoria": llega(1, 2, True), "tres_quintos": llega(3, 5),
                "unanimidad": llega(1, 1), "simple": fp > p["contra"] and fc > c["contra"]}[clase]

    if segunda_convocatoria:
        if p["presentes"] < p["favor"] + p["contra"] or c["presentes"] < c["favor"] + c["contra"]:
            raise ValueError("presentes_* (incluidos los representados) no pueden ser menos que los que votaron.")
        exigida = "mayoría de los asistentes que represente más de la mitad de las cuotas presentes (art. 17.7)"
        avisos.append("Segunda convocatoria: que los ausentes del art. 17.8 sumen también aquí lo discute la doctrina; "
                      "no se suman.")
    else:
        exigida = {"tercio": "un tercio de los propietarios y un tercio de las cuotas",
                   "mayoria": "mayoría del total de propietarios y de cuotas",
                   "tres_quintos": "tres quintas partes del total de propietarios y de cuotas",
                   "unanimidad": "unanimidad del total de propietarios y de cuotas",
                   "simple": "mayoría simple de propietarios y de cuotas (más a favor que en contra)"}[clase]
    con_presentes = cumple(p["favor"], c["favor"])
    suman = cuentan_ausentes and not privativo and not segunda_convocatoria
    con_ausentes = cumple(p["favor"] + p["ausentes"], c["favor"] + c["ausentes"]) if suman else con_presentes
    if con_presentes:
        resultado = "APROBADO con los votos de la junta"
    elif con_ausentes:
        resultado = ("APROBADO PROVISIONALMENTE: solo llega sumando a los ausentes; queda aprobado si ninguno manifiesta "
                     "su discrepancia al secretario en 30 días naturales desde que se le notifique el acta (art. 17.8)")
    else:
        resultado = "NO APROBADO" + (" (ni sumando a los ausentes)" if suman else "")
    if not cuentan_ausentes or privativo:
        avisos.append("Aquí no se suman los ausentes: el coste no se puede repercutir a quien no votó a favor o la obra "
                      "es para uso privativo (art. 17.8).")
    if clase == "simple":
        avisos.append("'Mayoría simple' (art. 17.2, eficiencia energética) se cuenta aquí como más votos a favor que en "
                      "contra, en propietarios y en cuotas; su lectura no es pacífica. Solo vale si la cuota anual, "
                      "descontadas las ayudas, no supera doce mensualidades ordinarias.")
    if acuerdo == "mejoras_no_exigibles":
        avisos.append("Si la cuota de instalación supera tres mensualidades ordinarias, el disidente no queda obligado "
                      "(art. 17.4).")
    if not con_presentes and acuerdo == "ordinario" and not segunda_convocatoria:
        avisos.append("Si no se alcanza, en segunda convocatoria basta la mayoría de los asistentes (repite con "
                      "segunda_convocatoria=True) y, si tampoco, cabe pedir al juez que resuelva en equidad en el mes "
                      "siguiente (art. 17.7).")
    return _con_normas({"acuerdo": acuerdo, "apartado": f"art. {apartado} LPH", "mayoria_exigida": exigida,
                        "resultado_votacion": resultado,
                        "votos": {"propietarios": f"{p['favor']} a favor de {propietarios}" + (
                                      f" (+{p['ausentes']} ausentes)" if suman and p["ausentes"] else ""),
                                  "cuotas": f"{_num(c['favor'])} a favor de {_num(cuotas_total)}" + (
                                      f" (+{_num(c['ausentes'])} de ausentes)" if suman and c["ausentes"] else "")},
                        "avisos": avisos + ["Cuenta los votos; no valora si el acuerdo encaja en ese apartado ni la "
                                            "validez de la convocatoria, que decide el profesional."]}, [ficha])


# ---------- Catálogo: una herramienta las sirve todas ----------
# nombre -> (área, qué hace, función, va también en la light)
CATALOGO = {
    "plazo": ("procesal y administrativo", "Vencimiento de un plazo legal con festivos oficiales.",
              calcular_plazo, True),
    "intereses": ("civil y tributario", "Intereses legales, de demora o procesales entre dos fechas, con el tipo de cada año.",
                  intereses, True),
    "plazo_pago": ("tributario", "Último día para pagar una liquidación (voluntaria) o una providencia de apremio.",
                   plazo_pago, True),
    "recargo_extemporaneo": ("tributario", "Recargo por presentar fuera de plazo sin requerimiento, con intereses si "
                             "pasa de un año.", recargo_extemporaneo, False),
    "recargos_ejecutivos": ("tributario", "Recargos ejecutivo, de apremio reducido y ordinario de una deuda.",
                            recargos_ejecutivos, False),
    "prorrata_iva": ("tributario", "Prorrata general del IVA a partir de los importes anuales.", prorrata_iva, False),
    "despido": ("laboral", "Indemnización por despido improcedente, objetivo o fin de contrato temporal.",
                indemnizacion_despido, False),
    "embargo": ("laboral y procesal", "Parte embargable de un salario o pensión con el SMI del año.",
                embargo_salario, False),
    "costas_limite": ("procesal", "Tope de las costas del art. 394.3 LEC (un tercio de la cuantía).", costas_limite, False),
    "actualizacion_renta": ("civil y arrendamientos", "Actualización anual de la renta del alquiler (art. 18 LAU) con el "
                            "IRAV del INE como índice o como tope.", actualizacion_renta, True),
    "plazo_retracto": ("civil y arrendamientos", "Vencimiento del tanteo y el retracto del arrendatario (art. 25 LAU) y del "
                       "retracto legal de comuneros y colindantes (art. 1524 CC).", plazo_retracto, True),
    "mayoria_lph": ("civil y arrendamientos", "Si un acuerdo de la junta de propietarios alcanza la mayoría del art. 17 "
                    "LPH (con los ausentes del 17.8 y la segunda convocatoria).", mayoria_lph, True),
}


def _visibles() -> dict:
    import perfil
    return {k: v for k, v in CATALOGO.items() if v[3] or not perfil.LIGHT}


def calculadoras(area: str = "") -> dict:
    lista = []
    for nombre, (ar, que, fn, _l) in _visibles().items():
        if area and _sin_acentos(area).lower() not in _sin_acentos(ar).lower():
            continue
        firma = inspect.signature(fn)
        lista.append({"calculadora": nombre, "area": ar, "que": que,
                      "datos": {p.name: ("obligatorio" if p.default is inspect.Parameter.empty else f"opcional ({p.default!r})")
                                for p in firma.parameters.values()},
                      **({"nota": " ".join(fn.__doc__.split())[:800]} if fn.__doc__ else {})})
    return {"calculadoras": lista, "uso": "calcular(calculadora, datos={...}) con los nombres de 'datos'.",
            "como_funcionan": "Antes de calcular, cada una lee en el BOE el texto vigente de los artículos de los que sale y "
                              "usa sus números: si la ley ha cambiado, calcula con lo nuevo y lo avisa; si no reconoce la "
                              "regla, el resultado sale como A REVISAR."}


def calcular(calculadora: str, datos: dict | None = None) -> dict:
    nombre = _sin_acentos((calculadora or "").strip().lower()).replace(" ", "_")
    visibles = _visibles()
    if nombre not in visibles:
        raise ValueError(f"calculadora: una de {', '.join(visibles)} (calculadoras() dice qué datos pide cada una).")
    fn = visibles[nombre][2]
    datos = dict(datos or {})
    admitidos = inspect.signature(fn).parameters
    if (sobran := [k for k in datos if k not in admitidos]):
        raise ValueError(f"'{nombre}' no admite {', '.join(sobran)}; admite: {', '.join(admitidos)}.")
    if (faltan := [k for k, p in admitidos.items() if p.default is inspect.Parameter.empty and k not in datos]):
        raise ValueError(f"'{nombre}' necesita: {', '.join(faltan)}.")
    try:
        return {"calculadora": nombre, **fn(**datos)}
    except TypeError as e:
        raise ValueError(f"Datos no válidos para '{nombre}': {e}") from None
