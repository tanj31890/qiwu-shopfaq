"""Freeze a recognition threshold against the full calibration menu."""

import math


def cutoff(rows):
    if not rows or any(not math.isfinite(margin) for margin,_ in rows):
        raise ValueError('Expected finite calibration margins')
    return math.nextafter(max(0.,max((m for m,correct in rows if not correct),default=0.)),math.inf)


def result(rows,threshold):
    accepted = [(m,good) for m,good in rows if m>=threshold]
    return {'choices':len(rows),'accepted':len(accepted),'correctly_accepted':sum(good for _,good in accepted),
            'wrongly_accepted':sum(not good for _,good in accepted)}


def calibrate(history,menu):
    previous = cutoff(history)
    current = cutoff(history+menu)
    return current,{'previous_target_only_threshold':previous,'full_menu_threshold':current,
                    'all_options_at_previous_threshold':result(menu,previous),
                    'all_options_at_full_menu_threshold':result(menu,current)}
