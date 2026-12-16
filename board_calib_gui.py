#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""标定采集（板端外接屏版，v2 —— 检测与显示分离，不卡画面）

v1 慢的原因：findChessboardCornersSB 板端实测 ~236ms/次，经典方法 ~1.5s/次；
    v1 每帧同步调用，且 SB 失败后回退经典 → 帧率 <1fps。
v2 修复：
    * 棋盘格检测放到独立线程，显示线程只做采集+缩放+画图
    * 只在 640x360 小图上跑 SB（约 4x 快），坐标乘 2 映射回 1280x720
    * 不再回退经典方法
    * 清晰度在 320x180 上算
    * 自动保存用的是「检测时那一帧」（保证角点与图像一致）

运行：
    DISPLAY=:0 XAUTHORITY=/home/HwHiAiUser/.Xauthority \
      /usr/local/miniconda3/bin/python -u calib_gui.py \
      --camera 0 --width 1280 --height 720 --pattern 9x6 --outdir calib_imgs --target 20
"""
from __future__ import annotations

import argparse
import threading
import time
from pathlib import Path

import cv2
import numpy as np

HERE = Path(__file__).resolve().parent

SHARED = {"frame": None}
DET = {"found": False, "corners": None, "frame": None, "n": 0, "t": 0.0, "ms": 0.0}
LOCK = threading.Lock()
CLICK = {"hit": False}
STOP = threading.Event()


def detector_thread(pattern, det_scale):
    """后台线程：不断取最新帧做棋盘格检测，结果写入 DET。"""
    while not STOP.is_set():
        with LOCK:
            fr = SHARED["frame"]
        if fr is None:
            time.sleep(0.01)
            continue
        t0 = time.time()
        small = cv2.resize(fr, None, fx=1.0 / det_scale, fy=1.0 / det_scale,
                           interpolation=cv2.INTER_AREA)
        gray = cv2.cvtColor(small, cv2.COLOR_BGR2GRAY)
        try:
            ok, corners = cv2.findChessboardCornersSB(gray, pattern, None)
        except Exception:
            ok, corners = False, None
        ms = (time.time() - t0) * 1000
        if ok and corners is not None:
            c = corners.reshape(-1, 2) * float(det_scale)
            with LOCK:
                DET.update(found=True, corners=c, frame=fr.copy(),
                           n=int(c.shape[0]), t=time.time(), ms=ms)
        else:
            with LOCK:
                DET.update(found=False, corners=None, frame=None,
                           n=0, t=time.time(), ms=ms)
        time.sleep(0.02)


def on_mouse(event, x, y, flags, param):
    if event == cv2.EVENT_LBUTTONDOWN:
        CLICK["hit"] = True


def compute_tilt(corners, cols=9, rows=6):
    """从 9x6 内角点估计透视倾斜度：左右边长度比 / 上下边长度比与 1 的偏差。

    正对时两边等长 -> ≈0；绕竖轴/横轴倾斜 15~30° 时 -> 约 8%~20%。
    返回 (lr_dev, tb_dev, max_dev)。
    """
    c = corners.reshape(rows, cols, 2)
    TL, TR = c[0, 0], c[0, -1]
    BL, BR = c[-1, 0], c[-1, -1]
    top = float(np.linalg.norm(TR - TL))
    bot = float(np.linalg.norm(BR - BL))
    left = float(np.linalg.norm(BL - TL))
    right = float(np.linalg.norm(BR - TR))
    lr = abs(left / right - 1.0) if right > 0 else 0.0
    tb = abs(top / bot - 1.0) if bot > 0 else 0.0
    return lr, tb, max(lr, tb)


def tilt_passes(tilt, min_tilt, mode):
    """Return whether the detected pose has enough perspective diversity."""
    if min_tilt <= 0:
        return tilt is not None
    if tilt is None:
        return False
    lr, tb, _ = tilt
    if mode == "both":
        return lr >= min_tilt and tb >= min_tilt
    if mode == "lr":
        return lr >= min_tilt
    if mode == "tb":
        return tb >= min_tilt
    return max(lr, tb) >= min_tilt


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--camera", type=int, default=0)
    ap.add_argument("--width", type=int, default=1280)
    ap.add_argument("--height", type=int, default=720)
    ap.add_argument("--pattern", default="9x6")
    ap.add_argument("--outdir", default="calib_imgs")
    ap.add_argument("--target", type=int, default=20)
    ap.add_argument("--min-move", type=float, default=15.0)
    ap.add_argument("--interval", type=float, default=1.5)
    ap.add_argument("--min-tilt", type=float, default=0.08,
                    help="保存所需的最小透视倾斜度（0.08=8%%）")
    ap.add_argument("--tilt-mode", choices=("both", "either", "lr", "tb"), default="both",
                    help="倾斜门槛：both=左右和上下都达标（推荐）；either=任一轴达标")
    ap.add_argument("--min-span", type=float, default=360.0,
                    help="自动保存所需的最小板子跨度（8 格方向的像素长度，默认 360≈每格45px）")
    ap.add_argument("--det-scale", type=int, default=2,
                    help="检测降采样倍数：2=640x360 检测（默认，快）")
    ap.add_argument("--disp-w", type=int, default=1920)
    ap.add_argument("--disp-h", type=int, default=1080)
    args = ap.parse_args()
    if args.det_scale < 1:
        ap.error("--det-scale 必须 >= 1")
    if args.target < 1:
        ap.error("--target 必须 >= 1")

    try:
        pattern = tuple(int(x) for x in args.pattern.lower().split("x"))
    except ValueError:
        ap.error("--pattern 格式必须为 列x行，例如 9x6")
    if len(pattern) != 2 or min(pattern) < 2:
        ap.error("--pattern 格式必须为 列x行，且两个值都 >= 2")
    outdir = Path(args.outdir)
    if not outdir.is_absolute():
        outdir = HERE / outdir
    outdir.mkdir(parents=True, exist_ok=True)

    cap = cv2.VideoCapture(args.camera, cv2.CAP_V4L2)
    if not cap.isOpened():
        cap = cv2.VideoCapture(args.camera)
    if not cap.isOpened():
        raise SystemExit("摄像头打不开")
    cap.set(cv2.CAP_PROP_FOURCC, cv2.VideoWriter_fourcc(*"MJPG"))
    cap.set(cv2.CAP_PROP_FRAME_WIDTH, args.width)
    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, args.height)
    aw = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    ah = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    print(f"[CAM] {aw}x{ah}  det_scale={args.det_scale}", flush=True)
    if (aw, ah) != (args.width, args.height):
        cap.release()
        raise SystemExit(
            f"摄像头实际分辨率 {aw}x{ah} 与请求的 {args.width}x{args.height} 不一致；"
            "标定必须使用与后续运行一致的分辨率")

    WIN = "Calibration Capture"
    cv2.namedWindow(WIN, cv2.WINDOW_NORMAL)
    cv2.setWindowProperty(WIN, cv2.WND_PROP_FULLSCREEN, cv2.WINDOW_FULLSCREEN)
    cv2.setMouseCallback(WIN, on_mouse)

    thr = threading.Thread(target=detector_thread,
                           args=(pattern, args.det_scale), daemon=True)
    thr.start()

    DW, DH = args.disp_w, args.disp_h
    saved = 0
    last_corners = None
    last_save_t = 0.0
    last_file = ""
    sharp = 0.0
    frame_idx = 0
    t0 = time.time()
    fps_n = 0
    fps_t0 = time.time()
    fps_val = 0.0
    reject_until = 0.0
    print("[READY] 按 q 退出；点击画面手动保存", flush=True)

    while True:
        ok, frame = cap.read()
        if not ok or frame is None:
            time.sleep(0.01)
            continue
        frame_idx += 1
        with LOCK:
            SHARED["frame"] = frame
            det = dict(DET)

        tilt = None
        span8 = 0.0
        if det["found"] and det["corners"] is not None:
            tilt = compute_tilt(det["corners"], pattern[0], pattern[1])
            grid = det["corners"].reshape(pattern[1], pattern[0], 2)
            span_h = float(max(np.linalg.norm(grid[0, -1] - grid[0, 0]),
                               np.linalg.norm(grid[-1, -1] - grid[-1, 0])))
            # 将任意列数的棋盘格水平跨度统一换算为“8格等效跨度”。
            span8 = span_h * 8.0 / float(pattern[0] - 1)

        # 清晰度（降采样算，便宜）
        if frame_idx % 5 == 0:
            small = cv2.resize(frame, (320, 180), interpolation=cv2.INTER_AREA)
            sharp = float(cv2.Laplacian(cv2.cvtColor(small, cv2.COLOR_BGR2GRAY),
                                        cv2.CV_64F).var())

        # 自动与点击保存都必须使用“检测时的同一帧”，避免后台角点与当前画面错配。
        now = time.time()
        fresh = (now - det["t"]) < 0.8
        tilt_ok = tilt_passes(tilt, args.min_tilt, args.tilt_mode)
        size_ok = (args.min_span <= 0) or (span8 >= args.min_span)
        c2 = det["corners"]
        moved = False
        if c2 is not None:
            moved = (True if last_corners is None or last_corners.shape != c2.shape
                     else float(np.abs(c2 - last_corners).mean()) > args.min_move)
        ready = (det["found"] and det["frame"] is not None and fresh
                 and saved < args.target and tilt_ok and size_ok and moved)
        interval_ok = (now - last_save_t) >= args.interval
        saved_this_loop = False

        if ready and interval_ok:
            next_file = f"calib_{saved + 1:02d}.png"
            if cv2.imwrite(str(outdir / next_file), det["frame"]):
                saved += 1
                last_file = next_file
                last_corners = c2.copy()
                last_save_t = now
                saved_this_loop = True
                print(f"[SAVE {saved}/{args.target}] {last_file} corners={det['n']} "
                      f"sharp={sharp:.0f} det={det['ms']:.0f}ms", flush=True)
            else:
                print(f"[SAVE-ERROR] 无法写入 {outdir / next_file}", flush=True)

        # 点击不会绕过门槛；若同一轮已自动保存，则禁止再保存一次重复图。
        if CLICK["hit"]:
            CLICK["hit"] = False
            if saved_this_loop:
                print("[CLICK-IGNORED] 当前检测帧已自动保存", flush=True)
            elif saved < args.target and ready and interval_ok:
                next_file = f"calib_{saved + 1:02d}.png"
                if cv2.imwrite(str(outdir / next_file), det["frame"]):
                    saved += 1
                    last_file = next_file
                    last_corners = c2.copy()
                    last_save_t = now
                    print(f"[CLICK-SAVE {saved}/{args.target}] {last_file}", flush=True)
                else:
                    print(f"[SAVE-ERROR] 无法写入 {outdir / next_file}", flush=True)
            elif saved < args.target:
                reject_until = now + 2.5
                lr = tilt[0] * 100 if tilt else 0.0
                tb = tilt[1] * 100 if tilt else 0.0
                print(f"[CLICK-REJECT] found={det['found']} fresh={fresh} moved={moved} "
                      f"L/R={lr:.0f}% T/B={tb:.0f}% span={span8:.0f}px; "
                      f"mode={args.tilt_mode} need>={args.min_tilt*100:.0f}%", flush=True)

        # ---------- 显示 ----------
        vis = cv2.resize(frame, (DW, DH), interpolation=cv2.INTER_LINEAR)
        if det["found"] and det["corners"] is not None:
            for p in det["corners"]:
                cv2.circle(vis, (int(p[0] * DW / aw), int(p[1] * DH / ah)), 4,
                           (0, 255, 0), -1)
            cv2.putText(vis, f"FOUND  corners={det['n']}", (24, 60),
                        cv2.FONT_HERSHEY_SIMPLEX, 1.5, (0, 255, 0), 3)
        else:
            cv2.putText(vis, "NOT FOUND - move farther, change angle, avoid glare",
                        (24, 60), cv2.FONT_HERSHEY_SIMPLEX, 1.15, (0, 165, 255), 3)
        if tilt is not None:
            lr, tb, mx = tilt
            ok = tilt_ok
            cv2.putText(vis, f"TILT  L/R={lr*100:.0f}%  T/B={tb*100:.0f}%  "
                             + ("OK" if ok else f"mode={args.tilt_mode}, each need >={args.min_tilt*100:.0f}%"),
                        (24, 104), cv2.FONT_HERSHEY_SIMPLEX, 0.95,
                        (0, 255, 0) if ok else (0, 165, 255), 2)
        else:
            cv2.putText(vis, f"TILT  -- (need >={args.min_tilt*100:.0f}% when found)",
                        (24, 104), cv2.FONT_HERSHEY_SIMPLEX, 0.95, (150, 150, 150), 2)
        if det["found"]:
            sok = (args.min_span <= 0) or (span8 >= args.min_span)
            cv2.putText(vis, f"SIZE  8sq={span8:.0f}px (~{span8/8:.0f}px/sq)  "
                             + ("OK" if sok else f"too small, need >={args.min_span:.0f}px"),
                        (24, 148), cv2.FONT_HERSHEY_SIMPLEX, 0.95,
                        (0, 255, 0) if sok else (0, 165, 255), 2)
        else:
            cv2.putText(vis, f"SIZE  -- (need >={args.min_span:.0f}px = ~{args.min_span/8:.0f}px/sq)",
                        (24, 148), cv2.FONT_HERSHEY_SIMPLEX, 0.95, (150, 150, 150), 2)
        cv2.putText(vis, f"SAVED {saved}/{args.target}   sharp={sharp:.0f}",
                    (DW - 560, 60), cv2.FONT_HERSHEY_SIMPLEX, 1.0,
                    (0, 255, 0) if saved >= args.target else (0, 255, 255), 2)
        if last_file:
            cv2.putText(vis, f"last: {last_file}", (DW - 560, 150),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.8, (200, 200, 200), 2)
        cv2.putText(vis, f"fps={fps_val:.0f}  det={det['ms']:.0f}ms  "
                         f"Tilt board around vertical(+-30deg) and horizontal(+-30deg) axes",
                    (24, DH - 28), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (255, 255, 255), 2)
        if time.time() < reject_until:
            cv2.putText(vis, f"CLICK REJECTED - {args.tilt_mode} tilt and size/move gates required",
                        (24, DH - 70), cv2.FONT_HERSHEY_SIMPLEX, 1.1, (0, 0, 255), 3)
        cv2.imshow(WIN, vis)

        fps_n += 1
        if time.time() - fps_t0 >= 2.0:
            fps_val = fps_n / (time.time() - fps_t0)
            fps_n = 0
            fps_t0 = time.time()
            tv = f"{tilt[2]*100:.0f}%" if tilt else "-"
            print(f"[FPS] {fps_val:.1f}  det={det['ms']:.0f}ms  sharp={sharp:.0f}  "
                  f"found={det['found']}  tilt={tv}  span={span8:.0f}px", flush=True)

        k = cv2.waitKey(1) & 0xFF
        if k in (ord("q"), 27):
            break

    STOP.set()
    cap.release()
    cv2.destroyAllWindows()
    print(f"[DONE] saved={saved}/{args.target}  dir={outdir}", flush=True)


if __name__ == "__main__":
    main()
