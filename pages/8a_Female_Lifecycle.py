from datetime import date
from pathlib import Path
import sys
from typing import Any

import pandas as pd
import streamlit as st

# ===================================================
# 🖥️ PAGE CONFIGURATION & LAYOUT (MUST BE FIRST)
# ===================================================
st.set_page_config(
    page_title="Female Lifecycle & Breeding Lab",
    page_icon="🐑",
    layout="wide",
)

# ===================================================
# 📂 PATH MANAGEMENT
# ===================================================
APP_ROOT = Path(__file__).resolve().parent.parent
if str(APP_ROOT) not in sys.path:
    sys.path.insert(0, str(APP_ROOT))

try:
    from services import lifecycle_service as fsvc
except Exception:
    fsvc = None

try:
    from ui import lifecycle_ui as fui
except Exception:
    fui = None

try:
    import database as db
except Exception:
    db = None

try:
    from translations import (
        TRANSLATIONS,
        init_language_state,
        apply_rtl_styling,
        t as _shared_t,
    )
except Exception:
    TRANSLATIONS = {}
    init_language_state = None
    apply_rtl_styling = None
    _shared_t = None

# ===================================================
# 🔒 SECURITY ACCESS LOCK & LANGUAGE INITIALIZATION
# ===================================================
if not st.session_state.get("authenticated", False):
    st.warning("🔒 Access Denied. Please log in on the main Home Page first.")
    st.stop()

if callable(init_language_state):
    init_language_state()
if callable(apply_rtl_styling):
    apply_rtl_styling()

is_arabic = st.session_state.get("language", "English") == "العربية (Arabic)"
ar_dict = (
    TRANSLATIONS.get("العربية (Arabic)", {}) if isinstance(TRANSLATIONS, dict) else {}
)


def tr(en: str, ar: str) -> str:
    translate = getattr(fui, "tr", None) if fui is not None else None
    if callable(translate):
        try:
            out = translate(en, ar)
            if isinstance(out, str) and out.strip():
                return out
        except Exception:
            pass
    return ar if is_arabic else en


def localize_category(cat_val: Any) -> str:
    text = str(cat_val).strip() if pd.notna(cat_val) else ""
    if not is_arabic:
        return text
    cat_map = {
        "(Small) (Female)": "صغير - أنثى",
        "(Small) (Male)": "صغير - ذكر",
        "Pregnant": "حامل / عشار",
        "Ewes": "نعاج / أمهات",
        "Fattening": "تسمين",
        "Permanent Sire": "كبش رئيسي",
    }
    return cat_map.get(text, ar_dict.get(text, text))


def localize_status(status_val: Any) -> str:
    text = str(status_val).strip() if pd.notna(status_val) else ""
    if not is_arabic:
        return text
    status_map = {
        "Active/Healthy": "نشط / سليم",
        "Sold": "مباع",
        "Slaughtered": "مذبوح",
        "Died": "نافق",
        "Zakate": "زكاة",
        "LostTag#": "رقم الأذن مفقود",
        "Donate": "تبرع",
        "Sick": "مريض",
        "Vet": "تحت العلاج",
    }
    return status_map.get(text, ar_dict.get(text, text))


def localize_df_for_display(df: pd.DataFrame) -> pd.DataFrame:
    if df is None or df.empty or not is_arabic:
        return df
    out = df.copy()
    if "category" in out.columns:
        out["category"] = out["category"].apply(localize_category)
    if "old_category" in out.columns:
        out["old_category"] = out["old_category"].apply(localize_category)
    if "new_category" in out.columns:
        out["new_category"] = out["new_category"].apply(localize_category)
    if "current_category" in out.columns:
        out["current_category"] = out["current_category"].apply(localize_category)
    if "status" in out.columns:
        out["status"] = out["status"].apply(localize_status)

    col_map = {
        "tag_no": "رقم الأذن",
        "category": "الفئة",
        "current_category": "الفئة الحالية",
        "old_category": "الفئة السابقة",
        "new_category": "الفئة الجديدة",
        "status": "الحالة",
        "birth_date": "تاريخ الميلاد",
        "age_days": "العمر (يوم)",
        "gestation_day": "أيام الحمل",
        "latest_weight_kg": "آخر وزن (كجم)",
        "weight_kg": "الوزن (كجم)",
        "last_weigh_date": "تاريخ آخر وزن",
        "weigh_date": "تاريخ الوزن",
        "event_id": "رقم الحدث",
        "event_type": "نوع الحدث",
        "event_date": "تاريخ الحدث",
        "recorded_by": "سُجل بواسطة",
        "confirmed_by": "اعُتمد بواسطة",
        "transitioned_at": "تاريخ الترحيل",
        "notes": "ملاحظات",
    }
    return out.rename(columns={k: v for k, v in col_map.items() if k in out.columns})


def _safe_col(df: pd.DataFrame, col: str, default: Any = None) -> pd.Series:
    safe_col = getattr(fui, "safe_col", None) if fui is not None else None
    if callable(safe_col):
        try:
            result = safe_col(df, col, default)
            if isinstance(result, pd.Series):
                return result
        except Exception:
            pass
    if df is None or df.empty:
        return pd.Series([], dtype="object")
    if col in df.columns:
        return df[col]
    return pd.Series([default] * len(df), index=df.index)


def _read_df(sql: str, params: tuple[Any, ...] = ()) -> pd.DataFrame:
    if fsvc is not None and callable(getattr(fsvc, "_read_df", None)):
        try:
            res = fsvc._read_df(sql, params)
            if isinstance(res, pd.DataFrame):
                return res
        except Exception:
            pass
    if db is None:
        return pd.DataFrame()
    for fn_name in ("execute_custom_query", "run_query", "read_sql", "fetch_df"):
        fn = getattr(db, fn_name, None)
        if callable(fn):
            try:
                if fn_name == "execute_custom_query":
                    res = fn(sql, params, is_select=True)
                else:
                    res = fn(sql, params) if params else fn(sql)
                if isinstance(res, pd.DataFrame):
                    return res
                if isinstance(res, list):
                    return pd.DataFrame(res)
            except TypeError:
                try:
                    res = fn(sql)
                    if isinstance(res, pd.DataFrame):
                        return res
                except Exception:
                    pass
            except Exception:
                pass
    return pd.DataFrame()


def _write_sql(sql: str, params: tuple[Any, ...] = ()) -> tuple[bool, str]:
    if fsvc is not None and callable(getattr(fsvc, "_write_sql", None)):
        try:
            return fsvc._write_sql(sql, params)
        except Exception as exc:
            return False, str(exc)
    if db is None:
        return False, tr(
            "Database module is not available.", "وحدة قاعدة البيانات غير متاحة."
        )
    for fn_name in ("execute_custom_query", "execute_query"):
        fn = getattr(db, fn_name, None)
        if callable(fn):
            try:
                if fn_name == "execute_custom_query":
                    fn(sql, params, is_select=False)
                else:
                    fn(sql, params)
                return True, ""
            except Exception as exc:
                return False, str(exc)
    return False, tr(
        "No compatible write helper found in database.py.",
        "لم يتم العثور على دالة حفظ متوافقة في database.py.",
    )


@st.cache_data(ttl=120, show_spinner=False)
def _cached_female_df() -> pd.DataFrame:
    return _read_df(
        "SELECT * FROM public.view_female_lifecycle_tracker ORDER BY tag_no"
    )


def load_female_df() -> pd.DataFrame:
    if fui is not None and callable(getattr(fui, "load_female_lifecycle_df", None)):
        try:
            df = fui.load_female_lifecycle_df()
            if isinstance(df, pd.DataFrame):
                return df
        except Exception:
            pass
    return _cached_female_df()


def clear_female_caches() -> None:
    st.session_state.pop("df_herd_cached", None)
    if fui is not None:
        for fn_name in ("clear_female_caches", "_clear_lifecycle_caches"):
            fn = getattr(fui, fn_name, None)
            if callable(fn):
                try:
                    fn()
                except Exception:
                    pass
    try:
        _cached_female_df.clear()
    except Exception:
        pass
    try:
        st.cache_data.clear()
    except Exception:
        pass


def _record_mating_weight(
    tag_no: str,
    weight_kg: float,
    weigh_date: date,
    recorded_by: str,
    notes: str | None,
) -> tuple[bool, str]:
    if fsvc is not None:
        for fn_name in (
            "record_mating_readiness_weight",
            "save_mating_weight",
            "record_female_checkpoint_weight",
        ):
            fn = getattr(fsvc, fn_name, None)
            if callable(fn):
                try:
                    res = fn(
                        tag_no=tag_no,
                        weight_kg=weight_kg,
                        weigh_date=weigh_date,
                        recorded_by=recorded_by,
                        notes=notes,
                    )
                    if isinstance(res, dict):
                        return bool(res.get("ok")), str(res.get("error") or "")
                    if isinstance(res, tuple) and len(res) == 2:
                        return bool(res[0]), str(res[1] or "")
                except TypeError:
                    try:
                        res = fn(tag_no, weight_kg, weigh_date, recorded_by, notes)
                        if isinstance(res, dict):
                            return bool(res.get("ok")), str(res.get("error") or "")
                    except Exception as exc:
                        return False, str(exc)
                except Exception as exc:
                    return False, str(exc)

    return _write_sql(
        """
        INSERT INTO public.mating_readiness_weights (
            tag_no,
            weigh_date,
            weight_kg,
            recorded_by,
            notes
        )
        VALUES (%s, %s, %s, %s, %s)
        """,
        (
            str(tag_no).strip(),
            weigh_date.isoformat(),
            round(float(weight_kg), 2),
            recorded_by,
            notes,
        ),
    )


def _stage_female_transition(
    tag_no: str,
    target_category: str,
    event_date: date,
    confirmed_by: str,
    notes: str | None,
) -> tuple[bool, str]:
    if fsvc is not None:
        for fn_name in ("stage_female_transition", "stage_lifecycle_transition"):
            fn = getattr(fsvc, fn_name, None)
            if callable(fn):
                try:
                    res = fn(
                        tag_no=tag_no,
                        target_category=target_category,
                        event_date=event_date,
                        confirmed_by=confirmed_by,
                        notes=notes,
                    )
                    if isinstance(res, dict):
                        return bool(res.get("ok")), str(res.get("error") or "")
                except TypeError:
                    try:
                        res = fn(
                            tag_no, target_category, event_date, confirmed_by, notes
                        )
                        if isinstance(res, dict):
                            return bool(res.get("ok")), str(res.get("error") or "")
                    except Exception as exc:
                        return False, str(exc)
                except Exception as exc:
                    return False, str(exc)

    df_h = _read_df(
        "SELECT TRIM(category) AS category FROM public.herd WHERE TRIM(tag_no) = %s LIMIT 1",
        (str(tag_no).strip(),),
    )
    cur_cat = (
        str(df_h.iloc[0]["category"]).strip() if not df_h.empty else "(Small) (Female)"
    )
    ev_type = (
        "FEMALE_TO_PREGNANT" if target_category == "Pregnant" else "FEMALE_TO_EWES"
    )
    composed_notes = f"target_category={target_category}" + (
        f"|{notes}" if notes else ""
    )
    return _write_sql(
        """
        INSERT INTO public.animal_lifecycle_events (
            tag_no,
            event_type,
            event_date,
            category_before,
            category_after,
            confirmation_mode,
            confirmed_by,
            notes
        )
        VALUES (%s, %s, %s, %s, %s, 'ONE_CLICK_CONFIRM', NULL, %s)
        """,
        (
            str(tag_no).strip(),
            ev_type,
            event_date.isoformat(),
            cur_cat,
            cur_cat,
            composed_notes,
        ),
    )


def _get_pending_female_confirmations() -> pd.DataFrame:
    getter = (
        getattr(fsvc, "get_pending_female_confirmations", None)
        if fsvc is not None
        else None
    )
    if callable(getter):
        try:
            df_p = getter()
            if isinstance(df_p, pd.DataFrame):
                return df_p
        except Exception:
            pass
    return _read_df("""
        SELECT
            e.event_id,
            TRIM(e.tag_no) AS tag_no,
            TRIM(h.category) AS current_category,
            e.event_type,
            e.event_date,
            e.notes
        FROM public.animal_lifecycle_events e
        LEFT JOIN public.herd h
            ON TRIM(h.tag_no) = TRIM(e.tag_no)
        WHERE e.confirmation_mode = 'ONE_CLICK_CONFIRM'
          AND e.confirmed_by IS NULL
          AND e.event_type IN ('FEMALE_TO_PREGNANT', 'FEMALE_TO_EWES', 'FEMALE_LIFECYCLE_TRANSITION')
        ORDER BY e.event_date DESC, e.event_id DESC
        """)


def _confirm_female_staged_event(event_id: int, confirmed_by: str) -> tuple[bool, str]:
    confirm_female_staged_event = (
        getattr(fsvc, "confirm_female_staged_event", None) if fsvc is not None else None
    )
    if callable(confirm_female_staged_event):
        try:
            res = confirm_female_staged_event(int(event_id), confirmed_by=confirmed_by)
            if isinstance(res, tuple) and len(res) == 2:
                return bool(res[0]), str(res[1] or "")
            if isinstance(res, dict):
                return bool(res.get("ok")), str(res.get("error") or "")
        except Exception as exc:
            return False, str(exc)

    df_ev = _read_df(
        "SELECT * FROM public.animal_lifecycle_events WHERE event_id = %s LIMIT 1",
        (int(event_id),),
    )
    if df_ev.empty:
        return False, tr(
            f"Lifecycle event #{event_id} not found.",
            f"حدث دورة الحياة رقم #{event_id} غير موجود.",
        )
    row = df_ev.iloc[0]
    tag_no = str(row["tag_no"]).strip()
    ev_type = str(row["event_type"]).strip()
    old_cat = str(row.get("category_before") or "(Small) (Female)").strip()
    new_cat = "Pregnant" if ev_type == "FEMALE_TO_PREGNANT" else "Ewes"
    for part in str(row.get("notes") or "").split("|"):
        if part.startswith("target_category="):
            new_cat = part.split("=", 1)[1].strip() or new_cat

    ok_u, err_u = _write_sql(
        "UPDATE public.herd SET category = %s WHERE TRIM(tag_no) = %s",
        (new_cat, tag_no),
    )
    if not ok_u:
        return False, err_u

    ok_h, err_h = _write_sql(
        """
        INSERT INTO public.category_transition_history (
            tag_no,
            old_category,
            new_category,
            trigger_event_type,
            trigger_event_id,
            confirmation_mode,
            confirmed_by,
            notes
        )
        VALUES (%s, %s, %s, %s, %s, 'ONE_CLICK_CONFIRM', %s, %s)
        """,
        (
            tag_no,
            old_cat,
            new_cat,
            ev_type,
            int(event_id),
            confirmed_by,
            str(row.get("notes") or ""),
        ),
    )
    if not ok_h:
        return False, err_h

    _write_sql(
        """
        UPDATE public.animal_lifecycle_events
        SET category_before = %s,
            category_after = %s,
            confirmed_by = %s
        WHERE event_id = %s
        """,
        (old_cat, new_cat, confirmed_by, int(event_id)),
    )
    return True, ""


# ===================================================
# 🧭 HEADER & REFRESH CONTROLS (MATCHING PAGES 1–7)
# ===================================================
st.title(
    tr(
        "🐑 Female Lifecycle & Breeding Lab",
        "🐑 مختبر دورة حياة الإناث والتناسل",
    )
)
st.caption(
    tr(
        "Mating readiness weights write to public.mating_readiness_weights (growth_logs stays dedicated to Fattening). "
        "Transitions stage via ONE_CLICK_CONFIRM into Pregnant or Ewes.",
        "تسجيل أوزان جاهزية التلقيح في public.mating_readiness_weights (سجل growth_logs مخصص للتسمين فقط). "
        "الترحيل يتم بتأكيد بنقرة واحدة إلى Pregnant أو Ewes.",
    )
)

col_h1, col_h2, col_h3 = st.columns([2, 4, 2])
with col_h1:
    if db is not None and callable(getattr(db, "draw_home_button", None)):
        db.draw_home_button()
with col_h3:
    if st.button(
        tr("🔄 Refresh Female Data", "🔄 تحديث بيانات الإناث"), width="stretch"
    ):
        clear_female_caches()
        st.rerun()

st.markdown("---")

default_user = str(st.session_state.get("username", "admin") or "admin")
confirmed_by = (
    st.text_input(
        tr("Confirmed By (User / Role)", "المعتمد بواسطة (المستخدم / الدور)"),
        value=default_user,
        key="female_lab_confirmed_by",
    ).strip()
    or default_user
)

df_fem = load_female_df()
if df_fem.empty:
    st.info(
        tr(
            "No female lifecycle records found in public.view_female_lifecycle_tracker.",
            "لا توجد سجلات إناث في public.view_female_lifecycle_tracker.",
        )
    )
    st.stop()

cat_s = _safe_col(df_fem, "category", "").astype(str).str.strip()
stat_s = _safe_col(df_fem, "status", "").astype(str).str.strip()
age_num = pd.to_numeric(_safe_col(df_fem, "age_days", pd.NA), errors="coerce")
gest_num = pd.to_numeric(_safe_col(df_fem, "gestation_day", pd.NA), errors="coerce")

active_small_fem = df_fem.loc[
    (cat_s == "(Small) (Female)") & (stat_s == "Active/Healthy")
].copy()
weigh_271_330 = active_small_fem[
    age_num.reindex(active_small_fem.index).between(271, 330, inclusive="both")
]
past_330 = active_small_fem[age_num.reindex(active_small_fem.index) > 330]

preg_all = df_fem[cat_s == "Pregnant"].copy()
preg_active = preg_all[stat_s.reindex(preg_all.index) == "Active/Healthy"].copy()
preg_gt_140 = preg_active[gest_num.reindex(preg_active.index) > 140]
due_155_160 = preg_active[
    gest_num.reindex(preg_active.index).between(155, 160, inclusive="both")
]

ewes_all = df_fem[cat_s == "Ewes"].copy()
ewes_active = ewes_all[stat_s.reindex(ewes_all.index) == "Active/Healthy"].copy()

k1, k2, k3, k4, k5 = st.columns(5)
k1.metric(tr("Active (Small) (Female)", "إناث صغيرة نشطة"), str(len(active_small_fem)))
k2.metric(
    tr("Weigh Alert (271–330d)", "تنبيه وزن (271–330 يوم)"), str(len(weigh_271_330))
)
k3.metric(tr("Past Window (> 330d)", "تجاوز النافذة (> 330 يوم)"), str(len(past_330)))
k4.metric(
    tr("Pregnant (Active / Total)", "عشار (نشط / إجمالي)"),
    f"{len(preg_active)} / {len(preg_all)}",
)
k5.metric(tr("Active/Healthy Ewes", "أمهات نشطة/سليمة"), str(len(ewes_active)))

tab1, tab2, tab3, tab4 = st.tabs(
    [
        tr(
            "1. Alerts & Weighing (271–330d / >330d)",
            "1. التنبيهات والوزن (271–330 / >330)",
        ),
        tr("2. Transitions (1-Click)", "2. الترحيل (تأكيد بنقرة)"),
        tr("3. Pregnant & Ewes Tracker", "3. متابعة العشار والأمهات"),
        tr("4. Full Female Herd & Audit Trail", "4. سجل الإناث الكامل والتدقيق"),
    ]
)

with tab1:
    st.subheader(
        tr(
            "Mating Readiness Weighing Alerts (Target 35–38 kg at 271–330 Days)",
            "تنبيهات وزن جاهزية التلقيح (الهدف 35–38 كجم خلال 271–330 يوماً)",
        )
    )
    w_tags = (
        weigh_271_330["tag_no"].astype(str).tolist() if not weigh_271_330.empty else []
    )
    p_tags = past_330["tag_no"].astype(str).tolist() if not past_330.empty else []

    st.info(
        tr(
            f"271–330d Weighing Alert ({len(w_tags)}): {', '.join(w_tags) if w_tags else 'None'}",
            f"تنبيه وزن 271–330 يوم ({len(w_tags)}): {', '.join(w_tags) if w_tags else 'لا يوجد'}",
        )
    )
    if p_tags:
        st.warning(
            tr(
                f"Past 330d Follow-Up ({len(p_tags)}): {', '.join(p_tags)}",
                f"متابعة بعد 330 يوم ({len(p_tags)}): {', '.join(p_tags)}",
            )
        )

    cols_t1 = [
        c
        for c in [
            "tag_no",
            "status",
            "birth_date",
            "age_days",
            "latest_weight_kg",
            "last_weigh_date",
        ]
        if c in weigh_271_330.columns
    ]
    t1_view = weigh_271_330[cols_t1] if not weigh_271_330.empty else weigh_271_330
    st.dataframe(
        localize_df_for_display(t1_view),
        width="stretch",
        hide_index=True,
    )

    st.divider()
    st.markdown(
        tr(
            "#### Record Mating Readiness Weight (public.mating_readiness_weights Only)",
            "#### تسجيل وزن جاهزية التلقيح (في mating_readiness_weights فقط)",
        )
    )
    fem_tags = (
        active_small_fem["tag_no"].astype(str).tolist()
        if not active_small_fem.empty
        else []
    )
    if fem_tags:
        with st.form("female_tab1_weight_form"):
            fc1, fc2, fc3 = st.columns([2, 1, 1])
            f_tag = fc1.selectbox(
                tr("Tag #", "رقم الأذن"), options=fem_tags, key="f_wt_tag"
            )
            f_date = fc2.date_input(
                tr("Weigh Date", "تاريخ الوزن"), value=date.today(), key="f_wt_date"
            )
            f_kg = fc3.number_input(
                tr("Weight (kg)", "الوزن (كجم)"),
                min_value=1.0,
                max_value=150.0,
                value=36.5,
                step=0.5,
                key="f_wt_kg",
            )
            f_notes = st.text_input(
                tr("Notes (Optional)", "ملاحظات (اختياري)"), key="f_wt_notes"
            )
            if st.form_submit_button(
                tr("Save Mating Weight", "حفظ وزن التلقيح"), type="primary"
            ):
                ok_w, err_w = _record_mating_weight(
                    tag_no=f_tag,
                    weight_kg=f_kg,
                    weigh_date=f_date,
                    recorded_by=confirmed_by,
                    notes=f_notes.strip() or None,
                )
                if ok_w:
                    st.success(
                        tr(
                            f"Saved {f_kg} kg for Tag #{f_tag}.",
                            f"تم حفظ {f_kg} كجم للحيوان #{f_tag}.",
                        )
                    )
                    clear_female_caches()
                    st.rerun()
                else:
                    st.error(
                        err_w
                        or tr(
                            "Failed to save mating readiness weight.",
                            "تعذر حفظ وزن جاهزية التلقيح.",
                        )
                    )

with tab2:
    st.subheader(
        tr(
            "Stage Female Category Transition (ONE_CLICK_CONFIRM)",
            "تجهيز ترحيل فئة الإناث (تأكيد بنقرة واحدة)",
        )
    )
    stage_candidates = df_fem[
        cat_s.isin(["(Small) (Female)", "Pregnant"]) & (stat_s == "Active/Healthy")
    ]
    cand_tags = (
        stage_candidates["tag_no"].astype(str).tolist()
        if not stage_candidates.empty
        else []
    )
    target_labels = {
        "Pregnant": tr("Pregnant", "حامل / عشار (Pregnant)"),
        "Ewes": tr("Ewes", "نعاج / أمهات (Ewes)"),
    }
    if cand_tags:
        with st.form("female_tab2_stage_form"):
            sc1, sc2, sc3 = st.columns(3)
            s_tag = sc1.selectbox(
                tr("Tag #", "رقم الأذن"), options=cand_tags, key="f_tr_tag"
            )
            s_target = sc2.selectbox(
                tr("Target Category", "الفئة المستهدفة"),
                options=["Pregnant", "Ewes"],
                format_func=lambda x: str(target_labels.get(str(x), str(x))),
                key="f_tr_target",
            )
            s_date = sc3.date_input(
                tr("Event Date", "تاريخ الحدث"), value=date.today(), key="f_tr_date"
            )
            s_notes = st.text_input(
                tr("Notes (Optional)", "ملاحظات (اختياري)"), key="f_tr_notes"
            )
            if st.form_submit_button(
                tr(
                    "Stage Transition (Requires 1-Click Confirm)",
                    "تجهيز الترحيل (يتطلب تأكيداً بنقرة)",
                ),
                type="primary",
            ):
                ok_s, err_s = _stage_female_transition(
                    tag_no=s_tag,
                    target_category=s_target,
                    event_date=s_date,
                    confirmed_by=confirmed_by,
                    notes=s_notes.strip() or None,
                )
                if ok_s:
                    st.success(
                        tr(
                            f"Staged Tag #{s_tag} -> {s_target}. Confirm below.",
                            f"تم تجهيز الحيوان #{s_tag} -> {target_labels.get(s_target, s_target)}. أكد بالأسفل.",
                        )
                    )
                    clear_female_caches()
                    st.rerun()
                else:
                    st.error(
                        err_s
                        or tr(
                            "Failed to stage transition.",
                            "تعذر تجهيز الترحيل.",
                        )
                    )

    pend_df = _get_pending_female_confirmations()
    st.markdown(
        tr(
            "#### Pending One-Click Female Confirmations",
            "#### بانتظار التأكيد النهائي بنقرة واحدة",
        )
    )
    if pend_df is not None and not pend_df.empty:
        st.dataframe(
            localize_df_for_display(pend_df),
            width="stretch",
            hide_index=True,
        )
        for _, prow in pend_df.iterrows():
            ev_id = int(prow["event_id"])
            ptag = str(prow["tag_no"])
            pnotes = str(prow.get("notes") or "")
            c_lbl, c_act = st.columns([3, 1])
            c_lbl.write(
                tr(
                    f"Event #{ev_id} | Tag #{ptag} | {pnotes}",
                    f"حدث #{ev_id} | رقم الأذن #{ptag} | {pnotes}",
                )
            )
            if c_act.button(
                tr("Confirm Change", "تأكيد التغيير"), key=f"f_conf_{ev_id}"
            ):
                ok_c, err_c = _confirm_female_staged_event(
                    ev_id, confirmed_by=confirmed_by
                )
                if ok_c:
                    clear_female_caches()
                    st.rerun()
                else:
                    st.error(err_c)
    else:
        st.info(
            tr(
                "No staged female transitions waiting for confirmation.",
                "لا توجد ترحيلات إناث بانتظار التأكيد.",
            )
        )

with tab3:
    st.subheader(
        tr(
            "Pregnant (155–160d Gestation) & Active/Healthy Ewes Tracker",
            "متابعة العشار (حمل 155–160 يوم) والأمهات النشطة/السليمة",
        )
    )
    pk1, pk2, pk3 = st.columns(3)
    pk1.metric(
        tr("Pregnant (Active / Total)", "عشار (نشط / إجمالي)"),
        f"{len(preg_active)} / {len(preg_all)}",
    )
    pk2.metric(tr("Pregnant > 140d", "عشار > 140 يوم"), str(len(preg_gt_140)))
    pk3.metric(tr("Active/Healthy Ewes", "أمهات نشطة/سليمة"), str(len(ewes_active)))

    if not due_155_160.empty:
        due_tags = due_155_160["tag_no"].astype(str).tolist()
        st.warning(
            tr(
                f"Due-Soon Alert (Days 155–160): {', '.join(due_tags)}",
                f"تنبيه قرب الولادة (أيام 155–160): {', '.join(due_tags)}",
            )
        )
    else:
        st.info(
            tr(
                "Due-Soon Alert (Days 155–160): No Pregnant tags are currently inside the 155–160 day lambing window.",
                "تنبيه قرب الولادة (أيام 155–160): لا توجد حيوانات عشار ضمن فترة الولادة 155–160 يوماً حالياً.",
            )
        )

    cohort_labels = {
        "All Pregnant + Active/Healthy Ewes": tr(
            "All Pregnant + Active/Healthy Ewes",
            "جميع العشار + الأمهات النشطة/السليمة",
        ),
        "Pregnant Only": tr("Pregnant Only", "العشار فقط"),
        "Pregnant > 140d": tr("Pregnant > 140d", "عشار > 140 يوم"),
        "Active/Healthy Ewes Only": tr(
            "Active/Healthy Ewes Only", "الأمهات النشطة/السليمة فقط"
        ),
    }

    cohort_filter = st.selectbox(
        tr("Filter Cohort", "تصفية المجموعة"),
        options=list(cohort_labels.keys()),
        format_func=lambda x: str(cohort_labels.get(x, x)),
        key="f_tab3_cohort",
    )

    if cohort_filter == "Pregnant Only":
        t3_df = preg_active
    elif cohort_filter == "Pregnant > 140d":
        t3_df = preg_gt_140
    elif cohort_filter == "Active/Healthy Ewes Only":
        t3_df = ewes_active
    else:
        t3_df = pd.concat([preg_active, ewes_active], ignore_index=False)

    st.info(
        tr(
            f"Filtered Count: **{len(t3_df)}** record(s) — Cohort: **{cohort_filter}**.",
            f"عدد النتائج المصفاة: **{len(t3_df)}** سجل — المجموعة: **{cohort_labels.get(cohort_filter, cohort_filter)}**.",
        )
    )
    st.dataframe(
        localize_df_for_display(t3_df),
        width="stretch",
        hide_index=True,
    )

with tab4:
    st.subheader(
        tr(
            "Full Female Lifecycle View & Audit Trail",
            "عرض دورة حياة الإناث الكامل وسجل التدقيق",
        )
    )
    st.dataframe(
        localize_df_for_display(df_fem),
        width="stretch",
        hide_index=True,
    )

    st.divider()
    ac1, ac2 = st.columns(2)
    with ac1:
        st.caption(
            tr(
                "public.mating_readiness_weights",
                "سجل أوزان جاهزية التلقيح (mating_readiness_weights)",
            )
        )
        df_fw = _read_df(
            "SELECT * FROM public.mating_readiness_weights ORDER BY weigh_date DESC, weight_id DESC LIMIT 30"
        )
        st.dataframe(
            localize_df_for_display(df_fw),
            width="stretch",
            hide_index=True,
        )
    with ac2:
        st.caption(
            tr(
                "public.category_transition_history (Female)",
                "سجل ترحيل فئات الإناث (category_transition_history)",
            )
        )
        df_fh = _read_df(
            "SELECT * FROM public.category_transition_history WHERE old_category = '(Small) (Female)' ORDER BY transitioned_at DESC, transition_id DESC LIMIT 30"
        )
        st.dataframe(
            localize_df_for_display(df_fh),
            width="stretch",
            hide_index=True,
        )
