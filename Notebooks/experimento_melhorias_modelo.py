"""Experimento rapido de melhorias no preditor de preco (Joinville 2026-11).

Compara o modelo de producao atual (baseline) contra:
  E1. LightGBM nas features atuais (ganho puro de algoritmo)
  E2. LightGBM + novas features (condominio/IPTU, subtipos, KNN espacial OOF, bairro×tipo OOF)
  E3. LightGBM + novas features + alvo log(preco_por_m2)
  E4. CatBoost (mais iteracoes, categoricas nativas) + novas features (alvo valor e preco/m2)
  E5. HistGradientBoosting + novas features (alvo preco/m2)
  E6. Ensemble (media / Ridge OOF no espaco log)

Avaliacao 100% honesta no mesmo holdout de producao (train=17.206, test=5.736).
Todas as features derivadas do alvo sao calculadas OUT-OF-FOLD (KFold 5) no treino.
"""

from __future__ import annotations

import json
import re
import sys
import time
import warnings
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.linear_model import Ridge
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score
from sklearn.model_selection import KFold
from sklearn.neighbors import BallTree

warnings.filterwarnings("ignore")

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "src"))

from utils_topicos import aplicar_topicos  # noqa: E402

CIDADE = "joinville"
MES_REF = "2026-11"
PASTA = REPO / "dados" / CIDADE


# ── Metricas ─────────────────────────────────────────────────────────────────

def avaliar(nome: str, y_true: np.ndarray, y_pred: np.ndarray, tempo_s: float = 0.0) -> dict:
    y_pred = np.clip(y_pred, 1.0, None)
    rmse = float(np.sqrt(mean_squared_error(y_true, y_pred)))
    mae = float(mean_absolute_error(y_true, y_pred))
    r2 = float(r2_score(y_true, y_pred))
    r2_log = float(r2_score(np.log1p(y_true), np.log1p(y_pred)))
    err_pct = 100.0 * np.abs(y_true - y_pred) / y_true
    mdape = float(np.nanmedian(err_pct))
    mape = float(np.nanmean(err_pct))

    # Faixa 1M+ (onde esta o grosso do RMSE)
    m1 = y_true >= 1_000_000
    rmse_1m = float(np.sqrt(mean_squared_error(y_true[m1], y_pred[m1])))
    mdape_1m = float(np.nanmedian(err_pct[m1]))
    vies_1m = float(100.0 * np.nanmedian(y_pred[m1] - y_true[m1]) / np.nanmedian(y_true[m1]))

    return {
        "experimento": nome,
        "RMSE": rmse,
        "MAE": mae,
        "R2": r2,
        "R2_log": r2_log,
        "MdAPE%": mdape,
        "MAPE%": mape,
        "RMSE_1M+": rmse_1m,
        "MdAPE_1M+%": mdape_1m,
        "Vies_1M+%": vies_1m,
        "tempo_s": tempo_s,
    }


# ── Engenharia das novas features (sem leakage) ──────────────────────────────

_RE_SUITES = re.compile(r"\b([1-6])\s*su[ií]tes?\b", re.IGNORECASE)

SUBTIPO_PATTERNS = {
    "flag_cobertura": r"\bcobertura\b",
    "flag_duplex": r"\b(duplex|triplex)\b",
    "flag_sobrado": r"\bsobrado\b",
    "flag_condominio_fechado": r"\bcondom[ií]nio\s+fechado\b|\bcasa\s+de\s+condom[ií]nio\b|\bcasa\s+em\s+condom[ií]nio\b",
    "flag_geminado": r"\bgeminad[oa]\b",
    "flag_mobiliado": r"\bmobiliad[oa]\b|\bsemi[\s-]?mobiliad[oa]\b|\bdecorad[oa]\b",
    "flag_alto_padrao": r"\balto\s+padr[aã]o\b|\bluxo\b|\bpadr[aã]o\s+a\b",
    "flag_reformado": r"\breformad[oa]\b|\bmodernizad[oa]\b",
    "flag_comercial": r"\bcomercial\b|\bpr[eé]dio\s+inteiro\b|\bkitinetes?\b|\bquitinetes?\b",
}


def adicionar_features_basicas(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    texto = (
        df["titulo"].fillna("").astype(str) + " " + df["descricao"].fillna("").astype(str)
    )

    # Financeiras (ja existem no parquet, mas fora do modelo atual)
    for col in ("condominio", "iptu", "metragem_total", "metragem_util"):
        df[col] = pd.to_numeric(df.get(col), errors="coerce")

    # Limpa valores absurdos de condominio/iptu (erros de digitacao)
    df.loc[(df["condominio"] < 0) | (df["condominio"] > 30_000), "condominio"] = np.nan
    df.loc[(df["iptu"] < 0) | (df["iptu"] > 100_000), "iptu"] = np.nan

    df["tem_condominio"] = df["condominio"].notna().astype(int)
    df["tem_iptu"] = df["iptu"].notna().astype(int)
    df["condominio_por_metro"] = df["condominio"] / (df["metragem"] + 1.0)
    df["iptu_por_metro"] = df["iptu"] / (df["metragem"] + 1.0)

    # Area util vs total
    df["razao_util_total"] = np.where(
        (df["metragem_total"] > 0) & df["metragem_util"].notna(),
        np.clip(df["metragem_util"] / df["metragem_total"], 0.05, 2.0),
        np.nan,
    )
    df["area_extra"] = np.where(
        df["metragem_total"].notna(),
        np.clip(df["metragem_total"] - df["metragem"], 0.0, 5000.0),
        np.nan,
    )

    # Suites recuperadas do texto quando NaN
    suites_txt = texto.str.extract(_RE_SUITES)[0].astype(float)
    df["suites_enriquecida"] = df["suites"].fillna(suites_txt)
    df["suites_ausente"] = df["suites_enriquecida"].isna().astype(int)
    df["suites_por_quarto"] = df["suites_enriquecida"] / (df["quartos"] + 1.0)

    # Elevador unificado
    df["elevador_unificado"] = (
        (df.get("comum_elevador", 0).fillna(0).astype(int) == 1)
        | df.get("tem_elevador", False).fillna(False).astype(bool)
    ).astype(int)

    # Subtipos / padrao do texto
    for col, pat in SUBTIPO_PATTERNS.items():
        df[col] = texto.str.contains(pat, case=False, regex=True, na=False).astype(int)

    return df


def _knn_espacial_preco_m2(
    ref_df: pd.DataFrame,
    qry_df: pd.DataFrame,
    ks: tuple[int, ...] = (10, 30),
    mesmo_conjunto: bool = False,
) -> pd.DataFrame:
    """Mediana e std de log(preco_por_m2) dos k vizinhos mais proximos do mesmo tipo_imovel."""
    out = pd.DataFrame(index=qry_df.index)
    for k in ks:
        out[f"knn_pm2_med_{k}"] = np.nan
    out["knn_pm2_std_15"] = np.nan

    global_med = float(np.nanmedian(np.log1p(ref_df["preco_por_m2"].values)))

    for tipo, qry_g in qry_df.groupby("tipo_imovel"):
        ref_g = ref_df[ref_df["tipo_imovel"] == tipo]
        if len(ref_g) < max(ks) + 2:
            continue

        ref_coords = np.radians(ref_g[["lat", "lng"]].values)
        qry_coords = np.radians(qry_g[["lat", "lng"]].values)
        ref_vals = np.log1p(ref_g["preco_por_m2"].values)

        tree = BallTree(ref_coords, metric="haversine")
        max_k = max(ks) + (1 if mesmo_conjunto else 0)
        dists, idxs = tree.query(qry_coords, k=min(max_k, len(ref_g)))

        if mesmo_conjunto:
            # Exclui o proprio ponto (primeiro vizinho a distancia 0)
            idxs = idxs[:, 1:]

        vals_viz = ref_vals[idxs]
        for k in ks:
            kk = min(k, vals_viz.shape[1])
            out.loc[qry_g.index, f"knn_pm2_med_{k}"] = np.median(vals_viz[:, :kk], axis=1)
        kk15 = min(15, vals_viz.shape[1])
        out.loc[qry_g.index, "knn_pm2_std_15"] = np.std(vals_viz[:, :kk15], axis=1)

    for k in ks:
        out[f"knn_pm2_med_{k}"] = out[f"knn_pm2_med_{k}"].fillna(global_med)
    out["knn_pm2_std_15"] = out["knn_pm2_std_15"].fillna(0.0)
    return out


def _target_enc_bairro_tipo(
    ref_df: pd.DataFrame, qry_df: pd.DataFrame, smoothing: float = 10.0
) -> pd.DataFrame:
    """Target encoding suavizado por (bairro, tipo_imovel) em log(preco_por_m2) e metragem relativa."""
    ref = ref_df.copy()
    ref["_log_pm2"] = np.log1p(ref["preco_por_m2"])
    ref["_log_val"] = np.log1p(ref["valor_imovel"])

    prior_pm2 = float(ref["_log_pm2"].mean())
    prior_val = float(ref["_log_val"].mean())
    prior_met = float(ref["metragem"].median())

    grp = ref.groupby(["bairro", "tipo_imovel"]).agg(
        n=("_log_pm2", "count"),
        pm2_mean=("_log_pm2", "mean"),
        val_mean=("_log_val", "mean"),
        met_med=("metragem", "median"),
    )
    grp["bt_pm2"] = (grp["n"] * grp["pm2_mean"] + smoothing * prior_pm2) / (grp["n"] + smoothing)
    grp["bt_val"] = (grp["n"] * grp["val_mean"] + smoothing * prior_val) / (grp["n"] + smoothing)

    key_q = list(zip(qry_df["bairro"], qry_df["tipo_imovel"]))
    bt_pm2 = pd.Series(key_q, index=qry_df.index).map(grp["bt_pm2"]).fillna(prior_pm2)
    bt_val = pd.Series(key_q, index=qry_df.index).map(grp["bt_val"]).fillna(prior_val)
    bt_met = pd.Series(key_q, index=qry_df.index).map(grp["met_med"]).fillna(prior_met)

    return pd.DataFrame(
        {
            "bt_log_pm2": bt_pm2.values,
            "bt_log_val": bt_val.values,
            "metragem_rel_bt": qry_df["metragem"].values / np.maximum(bt_met.values, 10.0),
        },
        index=qry_df.index,
    )


def adicionar_features_oof(
    train: pd.DataFrame, test: pd.DataFrame, n_splits: int = 5
) -> tuple[pd.DataFrame, pd.DataFrame]:
    train = train.copy()
    test = test.copy()

    kf = KFold(n_splits=n_splits, shuffle=True, random_state=42)
    knn_oof = pd.DataFrame(index=train.index)
    te_oof = pd.DataFrame(index=train.index)

    for idx_tr, idx_va in kf.split(train):
        ref = train.iloc[idx_tr]
        va = train.iloc[idx_va]
        k_va = _knn_espacial_preco_m2(ref, va, ks=(10, 30), mesmo_conjunto=False)
        t_va = _target_enc_bairro_tipo(ref, va, smoothing=10.0)
        for col in k_va.columns:
            knn_oof.loc[va.index, col] = k_va[col]
        for col in t_va.columns:
            te_oof.loc[va.index, col] = t_va[col]

    knn_test = _knn_espacial_preco_m2(train, test, ks=(10, 30), mesmo_conjunto=False)
    te_test = _target_enc_bairro_tipo(train, test, smoothing=10.0)

    for col in knn_oof.columns:
        train[col] = knn_oof[col]
        test[col] = knn_test[col]
    for col in te_oof.columns:
        train[col] = te_oof[col]
        test[col] = te_test[col]

    return train, test


# ── Preparacao para modelos com categoricas nativas ──────────────────────────

def prep_lgbm(train: pd.DataFrame, test: pd.DataFrame, feat_cols: list[str], cat_cols: list[str]):
    X_tr = train[feat_cols].copy()
    X_te = test[feat_cols].copy()
    for c in cat_cols:
        cats = pd.Index(X_tr[c].astype(str).fillna("desconhecido").unique())
        X_tr[c] = pd.Categorical(X_tr[c].astype(str).fillna("desconhecido"), categories=cats)
        X_te[c] = pd.Categorical(X_te[c].astype(str).fillna("desconhecido"), categories=cats)
    return X_tr, X_te


def prep_catboost(train: pd.DataFrame, test: pd.DataFrame, feat_cols: list[str], cat_cols: list[str]):
    X_tr = train[feat_cols].copy()
    X_te = test[feat_cols].copy()
    for c in cat_cols:
        X_tr[c] = X_tr[c].astype(str).fillna("desconhecido")
        X_te[c] = X_te[c].astype(str).fillna("desconhecido")
    return X_tr, X_te


# ── Main ─────────────────────────────────────────────────────────────────────

def main():
    print("Carregando dados e modelo de producao...")
    train = pd.read_parquet(PASTA / f"{CIDADE}_train_{MES_REF}.parquet")
    test = pd.read_parquet(PASTA / f"{CIDADE}_test_{MES_REF}.parquet")
    topicos = joblib.load(PASTA / f"{CIDADE}_topicos_modelo.pkl")
    aplicar_topicos(train, topicos)
    aplicar_topicos(test, topicos)

    feat_info = json.loads(
        (PASTA / f"{CIDADE}_features_modelo_{MES_REF}.json").read_text(encoding="utf-8")
    )
    base_features: list[str] = feat_info["features"]
    cat_cols: list[str] = feat_info["features_categoricas"]

    y_train_val = train["valor_imovel"].values.astype(float)
    y_test_val = test["valor_imovel"].values.astype(float)
    y_train_log_val = np.log1p(y_train_val)
    y_train_log_pm2 = np.log1p(y_train_val / train["metragem"].values.astype(float))
    met_test = test["metragem"].values.astype(float)

    resultados = []
    preds_test = {}

    # ── E0: Baseline producao ────────────────────────────────────────────────
    t0 = time.perf_counter()
    modelo_prod = joblib.load(PASTA / f"{CIDADE}_modelo_geral_{MES_REF}.joblib")
    pred_base = np.expm1(modelo_prod.predict(test[base_features]))
    resultados.append(avaliar("E0_Baseline_GBDT_43f", y_test_val, pred_base, time.perf_counter() - t0))
    preds_test["E0_base"] = pred_base
    print("E0 concluido.")

    # ── Engenharia das novas features ────────────────────────────────────────
    t_fe = time.perf_counter()
    train_fe = adicionar_features_basicas(train)
    test_fe = adicionar_features_basicas(test)
    train_fe, test_fe = adicionar_features_oof(train_fe, test_fe, n_splits=5)
    print(f"Novas features criadas em {time.perf_counter() - t_fe:.1f}s.")

    novas_cols = [
        "condominio", "condominio_por_metro", "iptu", "iptu_por_metro",
        "tem_condominio", "tem_iptu",
        "metragem_total", "metragem_util", "razao_util_total", "area_extra",
        "suites_enriquecida", "suites_ausente", "suites_por_quarto",
        "elevador_unificado",
        *SUBTIPO_PATTERNS.keys(),
        "knn_pm2_med_10", "knn_pm2_med_30", "knn_pm2_std_15",
        "bt_log_pm2", "bt_log_val", "metragem_rel_bt",
    ]
    # Remove score_educacao (VIF=inf) e suites/comum_elevador substituidos
    remover = {"score_educacao"}
    features_plus = [c for c in base_features if c not in remover] + [
        c for c in novas_cols if c not in base_features
    ]
    print(f"Features: baseline={len(base_features)} | enriquecidas={len(features_plus)}")

    # ── E1: LightGBM nas features atuais ─────────────────────────────────────
    from lightgbm import LGBMRegressor

    t0 = time.perf_counter()
    X_tr_b, X_te_b = prep_lgbm(train, test, base_features, cat_cols)
    lgb_params = dict(
        n_estimators=1200,
        learning_rate=0.03,
        num_leaves=63,
        min_child_samples=20,
        subsample=0.8,
        subsample_freq=1,
        colsample_bytree=0.8,
        reg_alpha=0.5,
        reg_lambda=2.0,
        random_state=42,
        n_jobs=-1,
        verbose=-1,
    )
    m_lgb_base = LGBMRegressor(**lgb_params).fit(X_tr_b, y_train_log_val)
    pred_e1 = np.expm1(m_lgb_base.predict(X_te_b))
    resultados.append(avaliar("E1_LGBM_base_43f", y_test_val, pred_e1, time.perf_counter() - t0))
    preds_test["E1_lgb_base"] = pred_e1
    print("E1 concluido.")

    # ── E2: LightGBM + novas features (alvo log valor) ───────────────────────
    t0 = time.perf_counter()
    X_tr_p, X_te_p = prep_lgbm(train_fe, test_fe, features_plus, cat_cols)
    m_lgb_val = LGBMRegressor(**lgb_params).fit(X_tr_p, y_train_log_val)
    pred_e2 = np.expm1(m_lgb_val.predict(X_te_p))
    resultados.append(avaliar("E2_LGBM_plus_logVal", y_test_val, pred_e2, time.perf_counter() - t0))
    preds_test["E2_lgb_val"] = pred_e2
    print("E2 concluido.")

    # ── E3: LightGBM + novas features (alvo log preco/m2) ────────────────────
    t0 = time.perf_counter()
    m_lgb_pm2 = LGBMRegressor(**lgb_params).fit(X_tr_p, y_train_log_pm2)
    pred_e3 = np.expm1(m_lgb_pm2.predict(X_te_p)) * met_test
    resultados.append(avaliar("E3_LGBM_plus_logPm2", y_test_val, pred_e3, time.perf_counter() - t0))
    preds_test["E3_lgb_pm2"] = pred_e3
    print("E3 concluido.")

    # ── E3b: LightGBM Huber + novas features (alvo log preco/m2) ─────────────
    t0 = time.perf_counter()
    m_lgb_huber = LGBMRegressor(**{**lgb_params, "objective": "huber", "alpha": 0.3}).fit(
        X_tr_p, y_train_log_pm2
    )
    pred_e3b = np.expm1(m_lgb_huber.predict(X_te_p)) * met_test
    resultados.append(avaliar("E3b_LGBM_Huber_logPm2", y_test_val, pred_e3b, time.perf_counter() - t0))
    preds_test["E3b_lgb_huber"] = pred_e3b
    print("E3b concluido.")

    # ── E4: CatBoost (1500 iters, categoricas nativas) + novas features ──────
    from catboost import CatBoostRegressor

    X_tr_cb, X_te_cb = prep_catboost(train_fe, test_fe, features_plus, cat_cols)
    cb_params = dict(
        iterations=1500,
        depth=7,
        learning_rate=0.04,
        l2_leaf_reg=3.0,
        subsample=0.8,
        loss_function="RMSE",
        random_seed=42,
        verbose=0,
        thread_count=-1,
    )

    t0 = time.perf_counter()
    m_cb_val = CatBoostRegressor(**cb_params).fit(X_tr_cb, y_train_log_val, cat_features=cat_cols)
    pred_e4a = np.expm1(m_cb_val.predict(X_te_cb))
    resultados.append(avaliar("E4a_CatBoost_plus_logVal", y_test_val, pred_e4a, time.perf_counter() - t0))
    preds_test["E4a_cb_val"] = pred_e4a
    print("E4a concluido.")

    t0 = time.perf_counter()
    m_cb_pm2 = CatBoostRegressor(**cb_params).fit(X_tr_cb, y_train_log_pm2, cat_features=cat_cols)
    pred_e4b = np.expm1(m_cb_pm2.predict(X_te_cb)) * met_test
    resultados.append(avaliar("E4b_CatBoost_plus_logPm2", y_test_val, pred_e4b, time.perf_counter() - t0))
    preds_test["E4b_cb_pm2"] = pred_e4b
    print("E4b concluido.")

    # ── E5: HistGradientBoosting + novas features (alvo log preco/m2) ────────
    t0 = time.perf_counter()
    m_hgb = HistGradientBoostingRegressor(
        max_iter=800,
        learning_rate=0.04,
        max_leaf_nodes=63,
        min_samples_leaf=20,
        l2_regularization=1.0,
        categorical_features="from_dtype",
        random_state=42,
    ).fit(X_tr_p, y_train_log_pm2)
    pred_e5 = np.expm1(m_hgb.predict(X_te_p)) * met_test
    resultados.append(avaliar("E5_HistGB_plus_logPm2", y_test_val, pred_e5, time.perf_counter() - t0))
    preds_test["E5_hgb_pm2"] = pred_e5
    print("E5 concluido.")

    # ── E6: Ensembles simples no espaco log ──────────────────────────────────
    # Media geometrica (media no log) dos 4 melhores diversos
    log_ens_4 = (
        np.log1p(pred_e2)
        + np.log1p(pred_e3)
        + np.log1p(pred_e4a)
        + np.log1p(pred_e4b)
    ) / 4.0
    pred_e6a = np.expm1(log_ens_4)
    resultados.append(avaliar("E6a_Ens_LGBM+CB(val+pm2)", y_test_val, pred_e6a, 0.0))

    # Media incluindo HistGB e Baseline GBDT
    log_ens_all = (
        0.25 * np.log1p(pred_e2)
        + 0.25 * np.log1p(pred_e3)
        + 0.20 * np.log1p(pred_e4a)
        + 0.20 * np.log1p(pred_e4b)
        + 0.10 * np.log1p(pred_e5)
    )
    pred_e6b = np.expm1(log_ens_all)
    resultados.append(avaliar("E6b_Ens_LGBM+CB+HistGB", y_test_val, pred_e6b, 0.0))

    # ── Tabela final ─────────────────────────────────────────────────────────
    df_res = pd.DataFrame(resultados)
    df_res["dRMSE"] = df_res["RMSE"] - df_res.loc[0, "RMSE"]
    df_res["dMdAPE"] = df_res["MdAPE%"] - df_res.loc[0, "MdAPE%"]

    pd.set_option("display.max_columns", 20)
    pd.set_option("display.width", 180)
    print("\n" + "=" * 120)
    print("COMPARATIVO NO HOLDOUT DE PRODUCAO (5.736 imoveis)")
    print("=" * 120)
    fmt = df_res.copy()
    for c in ("RMSE", "MAE", "RMSE_1M+", "dRMSE"):
        fmt[c] = fmt[c].map(lambda v: f"{v:+,.0f}" if c == "dRMSE" else f"{v:,.0f}")
    for c in ("R2", "R2_log"):
        fmt[c] = fmt[c].map(lambda v: f"{v:.4f}")
    for c in ("MdAPE%", "MAPE%", "MdAPE_1M+%", "Vies_1M+%", "dMdAPE"):
        fmt[c] = fmt[c].map(lambda v: f"{v:+.2f}" if c in ("Vies_1M+%", "dMdAPE") else f"{v:.2f}")
    fmt["tempo_s"] = fmt["tempo_s"].map(lambda v: f"{v:.1f}s")
    print(fmt.to_string(index=False))

    # Top 15 features por gain do melhor LightGBM (E3)
    imp = pd.Series(
        m_lgb_pm2.booster_.feature_importance(importance_type="gain"),
        index=features_plus,
    ).sort_values(ascending=False)
    print("\nTop 15 features por gain (E3_LGBM_plus_logPm2):")
    for k, v in imp.head(15).items():
        tag = " [NOVA]" if k in novas_cols else ""
        print(f"  {k:30s} {v:12.1f}{tag}")


if __name__ == "__main__":
    main()
