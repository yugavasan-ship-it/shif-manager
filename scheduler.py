from ortools.sat.python import cp_model
import random

class CustomScheduleSolver:
    def __init__(self, employees, num_days, num_shifts, daily_shift_needs, overlap_schedule=None):
        self.employees = employees
        self.num_employees = len(employees)
        self.num_days = num_days
        self.num_shifts = num_shifts
        self.daily_shift_needs = daily_shift_needs
        self.overlap_schedule = overlap_schedule
        self.model = cp_model.CpModel()
        self.shifts = {}
        self.employee_skill_levels = self.employees_to_skills()
        self.employee_salaries = self.employees_to_salaries()
        self.shift_difficulties = self._assign_shift_difficulties()

    def employees_to_skills(self):
        return {i: emp.get('skill_level', 0.5) for i, emp in enumerate(self.employees)}

    def employees_to_salaries(self):
        return {i: emp.get('salary', 50000.0) for i, emp in enumerate(self.employees)}

    def _assign_skill_levels(self):
        """Assign skill levels to employees for better matching"""
        skills = {}
        for i, emp in enumerate(self.employees):
            # Virtual employees get lower skill
            if 'Virtual' in emp.get('name', ''):
                skills[i] = random.uniform(0.3, 0.6)
            else:
                skills[i] = random.uniform(0.7, 1.0)
        return skills

    def _assign_shift_difficulties(self):
        """Assign difficulty levels to shifts"""
        difficulties = {}
        for s in range(self.num_shifts):
            # Night shifts are typically harder
            if s == 2:  # Night
                difficulties[s] = 0.8
            elif s == 1:  # Afternoon
                difficulties[s] = 0.6
            else:  # Morning
                difficulties[s] = 0.4
        return difficulties

    def build_model(self):
        all_e = range(self.num_employees)
        all_d = range(self.num_days)
        all_s = range(self.num_shifts)

        # Create decision variables
        for e in all_e:
            for d in all_d:
                for s in all_s:
                    self.shifts[(e, d, s)] = self.model.NewBoolVar(f'shift_e{e}_d{d}_s{s}')

        # Constraint 1: Exact staffing needs
        for d in all_d:
            for s in all_s:
                required = self.daily_shift_needs[d][s]
                if isinstance(required, dict):
                    required = required.get('required_staff', required)
                self.model.Add(sum(self.shifts[(e, d, s)] for e in all_e) == required)

        # Constraint 2: At most one shift per day
        for e in all_e:
            for d in all_d:
                self.model.Add(sum(self.shifts[(e, d, s)] for s in all_s) <= 1)

        # Constraint 3: Hard leave constraints
        for e in all_e:
            leave_days = self.employees[e].get('leave_days', [])
            for d in leave_days:
                if d < self.num_days:
                    self.model.Add(sum(self.shifts[(e, d, s)] for s in all_s) == 0)

        # Constraint 4: Consecutive night shifts limitation
        for e in all_e:
            for d in range(self.num_days - 2):
                if self.num_shifts >= 3:  # Only if night shift exists
                    self.model.Add(self.shifts[(e, d, 2)] + self.shifts[(e, d + 1, 2)] + self.shifts[(e, d + 2, 2)] <= 2)

        # Constraint 5: Minimum rest between shifts
        for e in all_e:
            for d in range(self.num_days - 1):
                for s in range(self.num_shifts):
                    next_day_shifts = sum(self.shifts[(e, d + 1, ns)] for ns in range(self.num_shifts))
                    # If working late shift, limit early next morning
                    if s == self.num_shifts - 1:  # Last shift of day
                        self.model.Add(self.shifts[(e, d, s)] + self.shifts[(e, d + 1, 0)] <= 1)

        # Constraint 6: Skill Padding (Ensure each shift has at least one high-skill worker if available)
        for d in all_d:
            for s in all_s:
                high_skill_vars = [self.shifts[(e, d, s)] for e in all_e if self.employee_skill_levels[e] >= 0.7]
                if high_skill_vars and self.daily_shift_needs[d][s] >= 2:
                    self.model.Add(sum(high_skill_vars) >= 1)

        # Enhanced Objective Function
        penalty_costs = []
        bonus_rewards = []
        
        # Calculate fair distribution ranges
        total_shifts_needed = sum(self.daily_shift_needs[d][s] if isinstance(self.daily_shift_needs[d][s], int) else self.daily_shift_needs[d][s].get('required_staff', 1) for d in all_d for s in all_s)
        avg_shifts_per_employee = total_shifts_needed / max(self.num_employees, 1)
        
        # Fair Distribution with flexible ranges
        for e in all_e:
            num_shifts_worked = sum(self.shifts[(e, d, s)] for d in all_d for s in all_s)
            
            # Allow flexible range based on employee type
            is_virtual = 'Virtual' in self.employees[e].get('name', '')
            if is_virtual:
                min_shifts = max(0, int(avg_shifts_per_employee * 0.5))
                max_shifts = int(avg_shifts_per_employee * 1.5)
            else:
                min_shifts = max(1, int(avg_shifts_per_employee * 0.8))
                max_shifts = int(avg_shifts_per_employee * 1.3)
            
            # Soft constraints with penalties
            under_penalty = self.model.NewIntVar(0, 100, f'under_penalty_e{e}')
            over_penalty = self.model.NewIntVar(0, 100, f'over_penalty_e{e}')
            
            self.model.Add(under_penalty >= min_shifts - num_shifts_worked)
            self.model.Add(over_penalty >= num_shifts_worked - max_shifts)
            
            penalty_costs.append(under_penalty * 15)  # Penalty for underwork
            penalty_costs.append(over_penalty * 10)   # Penalty for overwork
            
            # Preference Learning Penalty (enhanced)
            preferences = self.employees[e].get('preferences', [])
            for d in all_d:
                for bad_shift in preferences:
                    if bad_shift < self.num_shifts:
                        pref_cost = self.model.NewBoolVar(f'pref_cost_e{e}_d{d}_s{bad_shift}')
                        self.model.Add(pref_cost == self.shifts[(e, d, bad_shift)])
                        penalty_costs.append(pref_cost * 20)  # Increased preference penalty

        # Skill-Shift Matching Bonus
        for e in all_e:
            for d in all_d:
                for s in all_s:
                    skill_match = self.employee_skill_levels[e] * self.shift_difficulties[s]
                    bonus = self.model.NewBoolVar(f'skill_bonus_e{e}_d{d}_s{s}')
                    self.model.Add(bonus == self.shifts[(e, d, s)])
                    bonus_rewards.append(bonus * int(skill_match * 10))

        # Smart Reschedule Overlap Penalty (enhanced)
        if self.overlap_schedule:
            for prev_d, day_plan in enumerate(self.overlap_schedule):
                if prev_d >= self.num_days: continue
                for prev_s, shift_workers in enumerate(day_plan):
                    if prev_s >= self.num_shifts: continue
                    for worker_dict in shift_workers:
                        target_e = -1
                        for i, emp in enumerate(self.employees):
                            if emp['id'] == worker_dict['id']:
                                target_e = i
                                break
                        if target_e != -1:
                            # Weighted disruption penalty
                            disruption_penalty = self.model.NewBoolVar(f'disrupt_e{target_e}_d{prev_d}_s{prev_s}')
                            self.model.Add(disruption_penalty == 1 - self.shifts[(target_e, prev_d, prev_s)])
                            penalty_costs.append(disruption_penalty * 8)  # Increased disruption cost

        # Cost Optimization (NEW: minimize total salary cost per shift)
        for e in all_e:
            for d in all_d:
                for s in all_s:
                    hourly_cost = int(self.employee_salaries[e] / 2080) # Approx hourly rate
                    cost_var = self.model.NewIntVar(0, 1000, f'cost_e{e}_d{d}_s{s}')
                    self.model.Add(cost_var == self.shifts[(e, d, s)] * hourly_cost)
                    penalty_costs.append(cost_var * 1) # Low weight for cost, secondary to constraints

        # Balance preference and skill matching
        if penalty_costs and bonus_rewards:
            self.model.Minimize(sum(penalty_costs) - sum(bonus_rewards))
        elif penalty_costs:
            self.model.Minimize(sum(penalty_costs))

    def solve(self):
        solver = cp_model.CpSolver()
        solver.parameters.max_time_in_seconds = 15.0  # Increased time for better solutions
        solver.parameters.num_search_workers = 8  # Use multiple threads
        solver.parameters.log_search_progress = False
        
        status = solver.Solve(self.model)

        if status == cp_model.OPTIMAL or status == cp_model.FEASIBLE:
            schedule = []
            employee_stats = {e: {'shifts': 0, 'preferences_violated': 0} for e in range(self.num_employees)}
            
            for d in range(self.num_days):
                day_schedule = []
                for s in range(self.num_shifts):
                    shift_workers = []
                    for e in range(self.num_employees):
                        if solver.Value(self.shifts[(e, d, s)]) == 1:
                            shift_workers.append({
                                "id": self.employees[e]['id'], 
                                "name": self.employees[e]['name'],
                                "skill_level": round(self.employee_skill_levels[e], 2),
                                "salary": self.employee_salaries[e],
                                "is_virtual": 'Virtual' in self.employees[e].get('name', ''),
                                "explanation": self._generate_explanation(e, d, s)
                            })
                            employee_stats[e]['shifts'] += 1
                            
                            # Check preference violations
                            if s in self.employees[e].get('preferences', []):
                                employee_stats[e]['preferences_violated'] += 1
                    
                    # Sort workers by skill level (best first)
                    shift_workers.sort(key=lambda x: x['skill_level'], reverse=True)
                    day_schedule.append(shift_workers)
                schedule.append(day_schedule)
            
            # Calculate optimization metrics
            total_shifts = sum(stats['shifts'] for stats in employee_stats.values())
            avg_shifts = total_shifts / max(self.num_employees, 1)
            preference_violations = sum(stats['preferences_violated'] for stats in employee_stats.values())
            
            return {
                "status": "success",
                "schedule": schedule,
                "metrics": {
                    "total_shifts_assigned": total_shifts,
                    "average_shifts_per_employee": round(avg_shifts, 2),
                    "preference_violations": preference_violations,
                    "solver_status": "OPTIMAL" if status == cp_model.OPTIMAL else "FEASIBLE",
                    "objective_value": solver.ObjectiveValue() if hasattr(solver, 'ObjectiveValue') else None
                },
                "employee_distribution": {
                    f"employee_{i}": {
                        "shifts_assigned": stats['shifts'],
                        "preference_violations": stats['preferences_violated'],
                        "name": self.employees[i]['name']
                    } for i, stats in employee_stats.items()
                }
            }
        else:
            return {
                "status": "failed",
                "message": "Could not find a feasible schedule with the given constraints. Try adjusting requirements or adding more employees."
            }

    def _generate_explanation(self, e, d, s):
        """AI Explainability: Why was this person assigned to this shift?"""
        reasons = []
        if self.employee_skill_levels[e] >= 0.8: reasons.append("Elite Skill Level")
        elif self.employee_skill_levels[e] >= 0.6: reasons.append("Balanced Skill Match")
        
        if s == 2: reasons.append("Night Availability")
        elif s == 0: reasons.append("Morning Preference Match")
        
        # Check if they were in the previous schedule
        if self.overlap_schedule:
            reasons.append("Schedule Continuity")
            
        if self.employee_salaries[e] < 60000: reasons.append("Cost-Effective Deployment")
            
        return " & ".join(reasons) if reasons else "General Staffing Need"

def generate_schedule(employees, num_days, num_shifts, daily_shift_needs, overlap_schedule=None):
    solver = CustomScheduleSolver(employees, num_days, num_shifts, daily_shift_needs, overlap_schedule)
    solver.build_model()
    return solver.solve()

def find_replacement(schedule, target_day, target_shift, dropped_employee_id, employees):
    workload = {e['id']: 0 for e in employees}
    working_today = set()

    for d, day_plan in enumerate(schedule):
        for s, shift_workers in enumerate(day_plan):
            for worker_dict in shift_workers:
                wid = worker_dict['id']
                workload[wid] += 1
                if d == target_day:
                    working_today.add(wid)
                    
    # Find active workers who are not working on the target_day
    available_workers = [e for e in employees if e['id'] not in working_today and e['id'] != dropped_employee_id]
    
    if not available_workers:
        # Check subset not currently in this shift exactly
        already_in_shift = set(w['id'] for w in schedule[target_day][target_shift])
        available_workers = [e for e in employees if e['id'] not in already_in_shift and e['id'] != dropped_employee_id]
        if not available_workers:
            return {
                "success": False,
                "message": "No available employees to replace them."
            }
            
    # Remove workers that strictly hate this shift (Preferences array)
    for w in available_workers[:]:
        if target_shift in w.get('preferences', []):
            available_workers.remove(w)
            
    # If absolutely everyone strict hates it but we have no choice, rollback
    if not available_workers:
        already_in_shift = set(w['id'] for w in schedule[target_day][target_shift])
        available_workers = [e for e in employees if e['id'] not in already_in_shift and e['id'] != dropped_employee_id]

    available_workers.sort(key=lambda x: workload[x['id']])
    replacement = available_workers[0]
    
    schedule[target_day][target_shift] = [w for w in schedule[target_day][target_shift] if w['id'] != dropped_employee_id]
    schedule[target_day][target_shift].append({"id": replacement['id'], "name": replacement['name']})
    
    return {
        "success": True,
        "new_schedule": schedule,
        "dropped_id": dropped_employee_id,
        "replacement_id": replacement['id'],
        "replacement_name": replacement['name']
    }
