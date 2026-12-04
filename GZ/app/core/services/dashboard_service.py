"""M-CO-06: вся математика дашборда (данные, без оформления)."""
from __future__ import annotations

from datetime import datetime, timedelta

from app.core.domain.models import MODE_QUARTER, MODE_YEAR, POKAZATELS
from app.core.utils.dates import q_bounds_yq, quarters_in_range, task_dt
from app.storage.repositories.plan_repo import PlanRepository
from app.storage.repositories.task_repo import TaskRepository


class DashboardService:
    def __init__(self, tasks: TaskRepository, plans: PlanRepository):
        self.tasks = tasks
        self.plans = plans

    @staticmethod
    def _annual_plan(plans: dict, mgmt: str, pok: str) -> float:
        node = plans.get(mgmt, {}).get(pok, 0)
        if isinstance(node, dict):
            try:
                return float(node.get('annual', node.get('default', 0)) or 0)
            except (TypeError, ValueError):
                return 0.0
        try:
            return float(node or 0)
        except (TypeError, ValueError):
            return 0.0

    @staticmethod
    def _quarter_plan(plans: dict, mgmt: str, pok: str, yq: tuple[int, int]) -> float:
        key = f'{yq[0]}-Q{yq[1]}'
        node = plans.get(mgmt, {}).get(pok, {})
        if isinstance(node, dict):
            ov = (node.get('quarters') or {}).get(key)
            if ov is None:
                ov = node.get(key)
            if ov is not None:
                try:
                    return float(ov)
                except (TypeError, ValueError):
                    pass
        return DashboardService._annual_plan(plans, mgmt, pok) / 4.0

    async def stats(self, table: str, mgmt: str, date_from: str, date_to: str, mode: str) -> dict:
        from_date = datetime.fromisoformat(date_from).date()
        to_date = datetime.fromisoformat(date_to).date()
        start_dt = datetime.combine(from_date, datetime.min.time())
        end_dt = datetime.combine(to_date, datetime.min.time()) + timedelta(days=1, seconds=-1)
        tasks = await self.tasks.get_all(table)
        filtered = [t for t in tasks
                    if (dt := task_dt(t.get('date'))) is not None and start_dt <= dt <= end_dt]
        plans = self.plans.get_plans()
        quarters = quarters_in_range(from_date, to_date)
        years = sorted({y for y, _ in quarters})
        default_mode = MODE_QUARTER if len(quarters) <= 1 else MODE_YEAR
        if mode not in (MODE_QUARTER, MODE_YEAR):
            mode = default_mode
        period_word = 'квартал' if mode == MODE_QUARTER else 'год'

        def plan_for(pok: str) -> float:
            if mode == MODE_QUARTER:
                return sum(self._quarter_plan(plans, mgmt, pok, yq) for yq in quarters)
            return sum(self._annual_plan(plans, mgmt, pok) for _ in years)

        per_pok = {}
        for pok in POKAZATELS:
            entered = sum(1 for t in filtered if (t.get('pokazatel') or '').strip() == pok)
            plan = plan_for(pok)
            per_pok[pok] = {'entered': entered, 'plan': plan,
                            'rest': max(plan - entered, 0.0), 'over': max(entered - plan, 0.0)}

        user_cnt: dict[str, int] = {}
        for t in filtered:
            u = t.get('user') or '—'
            user_cnt[u] = user_cnt.get(u, 0) + 1
        users = sorted(user_cnt.items(), key=lambda kv: kv[1])

        pts = [from_date]
        step = (7 - from_date.weekday()) % 7
        d = from_date + timedelta(days=step if step else 7)
        while d < to_date:
            pts.append(d)
            d += timedelta(days=7)
        if pts[-1] != to_date:
            pts.append(to_date)

        def ramp_at(pok: str, p) -> float:
            if mode == MODE_QUARTER:
                yq = (p.year, (p.month - 1) // 3 + 1)
                acc = 0.0
                for yq2 in quarters:
                    if yq2 < yq:
                        acc += self._quarter_plan(plans, mgmt, pok, yq2)
                    elif yq2 == yq:
                        qs, qe = q_bounds_yq(*yq2)
                        acc += self._quarter_plan(plans, mgmt, pok, yq2) * (((p - qs).days + 1) / ((qe - qs).days + 1))
                        break
                return acc
            acc = 0.0
            for yr in years:
                if yr < p.year:
                    acc += self._annual_plan(plans, mgmt, pok)
                elif yr == p.year:
                    y0, y1 = datetime(yr, 1, 1).date(), datetime(yr, 12, 31).date()
                    acc += self._annual_plan(plans, mgmt, pok) * (((p - y0).days + 1) / ((y1 - y0).days + 1))
                    break
            return acc

        pace = {'points': [p.strftime('%d.%m') for p in pts], 'series': []}
        for pok in POKAZATELS:
            pok_tasks = [t for t in filtered if (t.get('pokazatel') or '').strip() == pok]
            cum_fact, cum_plan = [], []
            for p in pts:
                p_dt = datetime.combine(p, datetime.min.time())
                cum_fact.append(sum(1 for t in pok_tasks if (task_dt(t.get('date')) or p_dt) <= p_dt))
                cum_plan.append(round(ramp_at(pok, p), 1))
            pace['series'].append({'name': f'{pok} — факт', 'data': cum_fact})
            pace['series'].append({'name': f'{pok} — план', 'data': cum_plan})

        return {
            'from': date_from, 'to': date_to, 'mode': mode, 'period_word': period_word,
            'auto_mode': default_mode, 'total': len(filtered),
            'per_pok': per_pok, 'users': users, 'pace': pace,
        }