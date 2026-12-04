from datetime import datetime, timedelta
from typing import Any, Dict, List


class CareerCalculators:
    """Transparent financial and academic calculators with explicit assumptions."""

    @classmethod
    def salary_hike(cls, current_ctc: float, new_ctc: float) -> Dict[str, Any]:
        if current_ctc <= 0:
            raise ValueError('Current salary/CTC must be greater than 0.')
        diff = new_ctc - current_ctc
        pct = round((diff / current_ctc) * 100, 2)
        return {
            'current_ctc': round(current_ctc, 2),
            'new_ctc': round(new_ctc, 2),
            'absolute_increase': round(diff, 2),
            'hike_percentage': pct,
            'monthly_gross_change': round(diff / 12, 2),
            'assumptions': ['Calculated on annual gross CTC before taxes and statutory deductions.'],
        }

    @classmethod
    def ctc_to_inhand_india(
        cls,
        annual_ctc: float,
        regime: str = 'new',
        employer_pf_annual: float = 21600.0,
        employee_pf_annual: float = 21600.0,
        variable_bonus_pct: float = 0.0,
    ) -> Dict[str, Any]:
        if annual_ctc <= 0:
            raise ValueError('Annual CTC must be greater than 0.')
        bonus = annual_ctc * (max(0.0, min(50.0, variable_bonus_pct)) / 100.0)
        fixed_gross = max(0.0, annual_ctc - employer_pf_annual - bonus)
        std_deduction = 75000.0 if regime == 'new' else 50000.0
        taxable = max(0.0, fixed_gross + bonus - std_deduction)

        tax = 0.0
        if regime == 'new':
            # Simplified Indian New Regime slabs (post-FY25/26 structure with ₹75k std deduction & ₹12L rebate check)
            if taxable <= 1200000:
                tax = 0.0
            else:
                slabs = [(400000, 0.0), (400000, 0.05), (400000, 0.10), (400000, 0.15), (400000, 0.20), (400000, 0.25), (float('inf'), 0.30)]
                rem = taxable
                for width, rate in slabs:
                    chunk = min(rem, width)
                    tax += chunk * rate
                    rem -= chunk
                    if rem <= 0:
                        break
        else:
            if taxable <= 500000:
                tax = 0.0
            else:
                slabs = [(250000, 0.0), (250000, 0.05), (500000, 0.20), (float('inf'), 0.30)]
                rem = taxable
                for width, rate in slabs:
                    chunk = min(rem, width)
                    tax += chunk * rate
                    rem -= chunk
                    if rem <= 0:
                        break

        cess = tax * 0.04
        total_tax = round(tax + cess, 2)
        prof_tax = 2400.0 if fixed_gross > 250000 else 0.0
        net_annual = max(0.0, fixed_gross + bonus - employee_pf_annual - total_tax - prof_tax)
        return {
            'annual_ctc': round(annual_ctc, 2),
            'regime': regime,
            'fixed_gross': round(fixed_gross, 2),
            'variable_bonus': round(bonus, 2),
            'standard_deduction': std_deduction,
            'taxable_income': round(taxable, 2),
            'estimated_annual_tax': total_tax,
            'employee_pf_annual': round(employee_pf_annual, 2),
            'professional_tax': prof_tax,
            'estimated_annual_inhand': round(net_annual, 2),
            'estimated_monthly_inhand': round(net_annual / 12.0, 2),
            'assumptions': [
                f'Uses {regime.upper()} tax regime with ₹{int(std_deduction):,} standard deduction and 4% health & education cess.',
                'Assumes standard ₹1,800/month employer & employee EPF unless overridden; actual payroll structure may vary.',
            ],
        }

    @classmethod
    def cgpa_to_percentage(cls, cgpa: float, formula: str = 'cbse_9_5') -> Dict[str, Any]:
        formulas = {
            'cbse_9_5': ('CBSE / AICTE Standard (CGPA × 9.5)', lambda c: c * 9.5, 10.0),
            'mumbai': ('Mumbai University (7.1 × CGPA + 11)', lambda c: 7.1 * c + 11.0, 10.0),
            'vtu': ('VTU / Engineering ((CGPA − 0.75) × 10)', lambda c: (c - 0.75) * 10.0, 10.0),
            'direct_10': ('Direct 10-Point (CGPA × 10)', lambda c: c * 10.0, 10.0),
            'us_4_scale': ('US 4.0 Scale ((GPA / 4.0) × 100)', lambda c: (c / 4.0) * 100.0, 4.0),
        }
        label, fn, max_scale = formulas.get(formula, formulas['cbse_9_5'])
        if cgpa < 0 or cgpa > max_scale:
            raise ValueError(f'CGPA must be between 0 and {max_scale} for {label}.')
        pct = round(max(0.0, min(100.0, fn(cgpa))), 2)
        return {
            'cgpa': cgpa,
            'scale': max_scale,
            'formula_name': label,
            'percentage': pct,
            'note': 'Verify against your university transcript conversion circular for official submissions.',
        }

    @classmethod
    def internship_stipend(cls, monthly_stipend: float, duration_months: int, hours_per_week: float = 40.0) -> Dict[str, Any]:
        if monthly_stipend < 0 or duration_months <= 0 or hours_per_week <= 0:
            raise ValueError('Provide non-negative stipend and positive duration/hours.')
        total = round(monthly_stipend * duration_months, 2)
        hourly = round(monthly_stipend / (hours_per_week * 4.33), 2)
        return {
            'monthly_stipend': monthly_stipend,
            'duration_months': duration_months,
            'total_stipend': total,
            'effective_hourly_rate': hourly,
        }

    @classmethod
    def notice_period(cls, resignation_date_str: str, notice_days: int, buyout_days: int = 0) -> Dict[str, Any]:
        dt = datetime.strptime(resignation_date_str, '%Y-%m-%d')
        served = max(0, notice_days - max(0, buyout_days))
        lwd = dt + timedelta(days=served)
        return {
            'resignation_date': resignation_date_str,
            'notice_days': notice_days,
            'buyout_days': buyout_days,
            'days_to_serve': served,
            'last_working_day': lwd.strftime('%Y-%m-%d'),
        }

    @classmethod
    def compare_offers(cls, offers: List[Dict[str, Any]]) -> Dict[str, Any]:
        if not offers:
            raise ValueError('Provide at least one offer to compare.')
        ranked = []
        for o in offers:
            base = float(o.get('base_salary') or 0)
            bonus = float(o.get('bonus') or 0)
            equity = float(o.get('annual_equity') or 0)
            col_index = max(0.5, float(o.get('cost_of_living_index') or 1.0))
            total = base + bonus + equity
            real_value = round(total / col_index, 2)
            ranked.append({
                'company': o.get('company', 'Offer'),
                'role': o.get('role', ''),
                'base_salary': base,
                'bonus': bonus,
                'annual_equity': equity,
                'total_annual_comp': round(total, 2),
                'col_adjusted_value': real_value,
            })
        ranked.sort(key=lambda x: x['col_adjusted_value'], reverse=True)
        return {'ranked_offers': ranked, 'top_adjusted': ranked[0]['company']}
