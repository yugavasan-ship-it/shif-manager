/**
 * ShiftAI Premium Frontend Controller
 * Enterprise-grade scheduling with AI explainability
 */

document.addEventListener('DOMContentLoaded', () => {
    // Initializer
    window.appInstance = new ShiftAI();
    window.appInstance.init();
});

class ShiftAI {
    constructor() {
        this.user = window.USER || { role: 'employee', role_level: 1 };
        this.currentNeeds = null;
        this.currentSchedule = null;
        this.emergencyMode = false;
        this.token = localStorage.getItem('auth_token') || null;
        
        // Cache DOM elements
        this.els = {
            scheduleContainer: document.getElementById('schedule-container'),
            aiInsights: document.getElementById('ai-insights-container'),
            activityLog: document.getElementById('activity-log-container'),
            toastContainer: document.getElementById('toast-container'),
            emergencyBanner: document.getElementById('emergency-banner'),
            simulationModal: document.getElementById('simulation-modal'),
            systemStatus: document.getElementById('system-status')
        };
    }

    getAuthHeaders() {
        const headers = { 'Content-Type': 'application/json' };
        if (this.token) {
            headers['Authorization'] = `Bearer ${this.token}`;
        }
        return headers;
    }

    async init() {
        console.log('ShiftAI Initializing for:', this.user.username);
        this.setupEventListeners();
        this.loadDashboard();
        this.updateUIPermissions();
        lucide.createIcons();
    }

    setupEventListeners() {
        // Core Actions
        document.getElementById('btn-refresh')?.addEventListener('click', () => this.loadDashboard());
        document.getElementById('btn-generate-main')?.addEventListener('click', () => this.handleGenerateSchedule());
        document.getElementById('btn-simulate')?.addEventListener('click', () => this.handleSimulation());
        document.getElementById('btn-draft')?.addEventListener('click', () => this.handleSaveDraft());
        document.getElementById('btn-emergency')?.addEventListener('click', () => this.toggleEmergency());
        document.getElementById('btn-logout-icon')?.addEventListener('click', () => this.logout());
        document.getElementById('btn-close-sim')?.addEventListener('click', () => this.toggleModal('simulationModal', false));
        document.getElementById('btn-apply-sim')?.addEventListener('click', () => this.handleSaveDraft());
        document.getElementById('btn-view-alerts')?.addEventListener('click', () => this.showToast('No new alerts to display.', 'info'));
        
        // Bulk Import (Admin)
        document.getElementById('btn-bulk-import')?.addEventListener('click', () => document.getElementById('bulk-file-input').click());
        document.getElementById('bulk-file-input')?.addEventListener('change', (e) => this.handleBulkUpload(e));
        
        // HR Controls
        document.getElementById('btn-hr-import')?.addEventListener('click', () => document.getElementById('hr-file-input').click());
        document.getElementById('hr-file-input')?.addEventListener('change', (e) => this.handleHRImport(e));
        document.getElementById('btn-leave-mgmt')?.addEventListener('click', () => this.openLeaveManagement());
        document.getElementById('btn-employee-mgmt')?.addEventListener('click', () => this.openEmployeeManagement());
        
        // Supervisor Controls
        document.getElementById('btn-dept-schedule')?.addEventListener('click', () => this.openDepartmentSchedule());
        
        // Modal Controls
        document.getElementById('btn-close-leave')?.addEventListener('click', () => this.toggleModal('leave-modal', false));
        document.getElementById('btn-close-employee')?.addEventListener('click', () => this.toggleModal('employee-modal', false));
        document.getElementById('btn-close-dept-schedule')?.addEventListener('click', () => this.toggleModal('dept-schedule-modal', false));
        
        // Modal Actions
        document.getElementById('btn-refresh-leaves')?.addEventListener('click', () => this.loadLeaveRequests());
        document.getElementById('btn-refresh-employees')?.addEventListener('click', () => this.loadEmployees());
        document.getElementById('btn-refresh-dept-schedule')?.addEventListener('click', () => this.loadDepartmentSchedule());
        
        // Role Filter
        document.getElementById('role-filter')?.addEventListener('change', (e) => this.fetchSchedule(e.target.value));
        
        // Navigation (Mock)
        document.querySelectorAll('.nav-item').forEach(item => {
            item.addEventListener('click', (e) => {
                e.preventDefault();
                document.querySelectorAll('.nav-item').forEach(n => n.classList.remove('active'));
                item.classList.add('active');
                this.showToast(`Navigating to ${item.dataset.page}...`, 'info');
            });
        });
    }

    updateUIPermissions() {
        const adminControls = document.getElementById('admin-controls');
        const hrControls = document.getElementById('hr-controls');
        const supervisorControls = document.getElementById('supervisor-controls');
        
        // Hide all controls first
        if (adminControls) adminControls.style.display = 'none';
        if (hrControls) hrControls.style.display = 'none';
        if (supervisorControls) supervisorControls.style.display = 'none';
        
        // Show relevant controls based on role
        if (this.user.role === 'admin') {
            if (adminControls) adminControls.style.display = 'flex';
        } else if (this.user.role === 'hr') {
            if (hrControls) hrControls.style.display = 'flex';
        } else if (this.user.role === 'supervisor') {
            if (supervisorControls) supervisorControls.style.display = 'flex';
        }
    }

    async loadDashboard() {
        this.setLoading('scheduleContainer', true);
        try {
            await this.fetchSchedule();
            this.renderAIInsights();
            this.loadLogs();
            lucide.createIcons();
        } catch (err) {
            console.error(err);
            this.showToast('Network error while loading dashboard', 'error');
        } finally {
            this.setLoading('scheduleContainer', false);
        }
    }

    async fetchSchedule(role = '') {
        try {
            const url = role ? `/api/get_schedule?role=${role}` : '/api/get_schedule';
            const resp = await fetch(url, { headers: this.getAuthHeaders() });
            const data = await resp.json();
            
            if (data.status === 'success') {
                this.currentSchedule = data.data.new_schedule;
                this.renderSchedule(this.currentSchedule);
            } else {
                this.els.scheduleContainer.innerHTML = `<div class="empty-state"><i data-lucide="calendar-x"></i><p>${data.message}</p></div>`;
            }
            lucide.createIcons();
        } catch (err) {
            this.showToast('Failed to load schedule', 'error');
        }
    }

    renderSchedule(schedule) {
        if (!schedule) return;
        
        let html = '<table class="schedule-table">';
        html += '<thead><tr><th>Time Shift</th>';
        
        for(let i=0; i<7; i++) {
            const date = new Date();
            date.setDate(date.getDate() + i);
            html += `<th>${date.toLocaleDateString('en-US', {weekday: 'short', month: 'numeric', day: 'numeric'})}</th>`;
        }
        html += '</tr></thead><tbody>';

        const timings = [
            "Morning (08:00 - 16:00)",
            "Afternoon (16:00 - 00:00)",
            "Night (00:00 - 08:00)"
        ];

        for(let s=0; s<3; s++) {
            html += `<tr><td style="font-weight: 600; color: var(--text-dim); font-size: 0.8rem;">${timings[s]}</td>`;
            for(let d=0; d<7; d++) {
                const workers = (schedule[d] && schedule[d][s]) || [];
                html += '<td>';
                workers.forEach(w => {
                    const riskColor = w.risk?.level === 'High' ? 'var(--danger)' : (w.risk?.level === 'Moderate' ? 'var(--warning)' : 'var(--success)');
                    html += `
                        <div class="worker-tag ${this.user.role === 'admin' ? 'editable' : ''}" 
                             onclick="window.appInstance.handleManualEdit(${d}, ${s}, '${w.id}', '${w.name}')"
                             title="${w.explanation || 'Assigned by AI'}">
                            <span style="width: 8px; height: 8px; border-radius: 50%; background: ${riskColor}; display: inline-block;"></span>
                            ${w.name}
                        </div>
                    `;
                });
                if(workers.length === 0) html += `<span style="color: var(--text-dim); font-size: 0.75rem;">Unassigned</span>`;
                html += '</td>';
            }
            html += '</tr>';
        }

        html += '</tbody></table>';
        this.els.scheduleContainer.innerHTML = html;
    }

    renderAIInsights() {
        let html = `
            <div class="metrics-row" style="grid-template-columns: 1fr 1fr; margin-bottom: 1rem;">
                <div class="metric-card" style="padding: 0.75rem;">
                    <p class="label">Team Synergy</p>
                    <p class="value" style="font-size: 1.2rem;">92%</p>
                </div>
                <div class="metric-card" style="padding: 0.75rem;">
                    <p class="label">Fatigue Risk</p>
                    <p class="value" style="font-size: 1.2rem; color: var(--success);">Low</p>
                </div>
            </div>
            <div class="glass" style="padding: 1rem; font-size: 0.85rem; border-color: var(--primary-glow);">
                <p><i data-lucide="sparkles" style="width: 14px; color: var(--primary);"></i> AI Recommendation:</p>
                <p style="margin-top: 0.5rem; color: var(--text-muted);">
                    Scheduling <strong>Jane Doe</strong> for tomorrow's night shift provides optimal skill coverage while maintaining low fatigue levels.
                </p>
            </div>
        `;
        this.els.aiInsights.innerHTML = html;
        lucide.createIcons();
    }

    async loadLogs() {
        try {
            const resp = await fetch('/api/reschedule/logs');
            const data = await resp.json();
            if (data.status === 'success' && data.data.length > 0) {
                let html = '<ul style="list-style: none;">';
                data.data.slice(0, 5).forEach(log => {
                    html += `<li style="margin-bottom: 0.75rem; font-size: 0.85rem; padding-left: 1rem; border-left: 2px solid var(--primary);">
                        <p>${log.action_type}</p>
                        <small style="color: var(--text-dim);">${new Date(log.created_at).toLocaleString()}</small>
                    </li>`;
                });
                html += '</ul>';
                this.els.activityLog.innerHTML = html;
            } else {
                this.els.activityLog.innerHTML = '<p style="color: var(--text-dim); font-size: 0.85rem;">No recent activities.</p>';
            }
        } catch (e) {
            this.els.activityLog.innerHTML = '<p style="color: var(--danger); font-size: 0.85rem;">Failed to load logs.</p>';
        }
    }

    async handleGenerateSchedule() {
        if (!confirm('This will overwrite the current schedule with AI optimization. Proceed?')) return;
        
        this.showToast('Starting AI Optimization...', 'info');
        try {
            const resp = await fetch('/api/admin/schedule/auto-generate', { 
                method: 'POST',
                headers: this.getAuthHeaders()
            });
            const data = await resp.json();
            if (data.status === 'success') {
                this.showToast('Schedule optimized!', 'success');
                setTimeout(() => this.loadDashboard(), 1000);
            } else {
                this.showToast(`Optimization failed: ${data.message}`, 'error');
            }
        } catch (e) {
            this.showToast('Network error during optimization', 'error');
        }
    }

    async handleOldGenerate() {
        const predResp = await fetch('/api/predict', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ num_days: 7, num_shifts: 3 })
        });
        const predData = await predResp.json();
        
        if(predData.status === 'success') {
            this.currentNeeds = predData.data.daily_shift_needs;
            const genResp = await fetch('/api/schedule', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ daily_shift_needs: this.currentNeeds, num_days: 7, num_shifts: 3 })
            });
            const genData = await genResp.json();
            if(genData.status === 'success') {
                this.showToast('Schedule generated and broadcasted!', 'success');
                this.loadDashboard();
            } else {
                this.showToast(genData.message, 'error');
            }
        }
    }

    async handleBulkUpload(event) {
        const file = event.target.files[0];
        if (!file) return;

        const formData = new FormData();
        formData.append('file', file);

        this.showToast('Uploading employee data...', 'info');
        try {
            const resp = await fetch('/api/admin/bulk-upload', {
                method: 'POST',
                body: formData
            });
            const data = await resp.json();
            if (data.status === 'success') {
                this.showToast(data.message, 'success');
                this.loadDashboard();
            } else {
                this.showToast(data.message, 'error');
            }
        } catch (e) {
            this.showToast('Bulk upload failed', 'error');
        }
        event.target.value = '';
    }

    async handleManualEdit(day, shift, workerId, workerName) {
        if (this.user.role !== 'admin') return;

        const newId = prompt(`Manually replace ${workerName} with Worker ID:`);
        if (!newId) return;

        this.showToast('Updating schedule...', 'info');
        try {
            const resp = await fetch('/api/admin/schedule/update', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ day, shift, worker_id: workerId, new_worker_id: newId })
            });
            const data = await resp.json();
            if (data.status === 'success') {
                this.showToast('Override successful!', 'success');
                this.loadDashboard();
            } else {
                this.showToast(data.message, 'error');
            }
        } catch (e) {
            this.showToast('Update failed', 'error');
        }
    }

    async handleSimulation() {
        this.showToast('Running AI Simulation...', 'info');
        const resp = await fetch('/api/schedule/simulate', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ daily_shift_needs: this.currentNeeds || [], num_days: 7, num_shifts: 3 })
        });
        const data = await resp.json();
        
        if(data.status === 'success') {
            const resultsDiv = document.getElementById('simulation-results');
            resultsDiv.innerHTML = `
                <p>Staff Assigned: ${data.data.total_assignments_made}</p>
                <p>Coverage: 100%</p>
            `;
            this.toggleModal('simulationModal', true);
        }
    }

    async handleSaveDraft() {
        this.showToast('Saving draft...', 'info');
        const resp = await fetch('/api/schedule/draft', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ daily_shift_needs: this.currentNeeds || [], num_days: 7, num_shifts: 3 })
        });
        const data = await resp.json();
        if(data.status === 'success') {
            this.showToast('Draft version saved.', 'success');
        }
    }

    async toggleEmergency() {
        const resp = await fetch('/api/emergency/toggle', { method: 'POST' });
        const data = await resp.json();
        if (data.status === 'success') {
            this.emergencyMode = data.emergency_mode;
            this.els.emergencyBanner.style.display = this.emergencyMode ? 'block' : 'none';
            this.showToast(data.message, this.emergencyMode ? 'warning' : 'success');
        }
    }

    showToast(message, type = 'info') {
        const toast = document.createElement('div');
        toast.className = `glass animate-up`;
        toast.style.padding = '0.75rem 1.5rem';
        toast.style.marginBottom = '0.5rem';
        toast.style.minWidth = '250px';
        toast.style.borderLeft = `4px solid var(--${type})`;
        toast.innerHTML = `<p style="font-size: 0.9rem;">${message}</p>`;
        
        if (this.els.toastContainer) {
            this.els.toastContainer.appendChild(toast);
            setTimeout(() => toast.remove(), 4000);
        }
    }

    toggleModal(modalId, show) {
        const modal = document.getElementById(modalId);
        if (modal) modal.style.display = show ? 'flex' : 'none';
    }

    setLoading(elKey, isLoading) {
        // Simple loading indicator
    }

    async logout() {
        await fetch('/api/logout', { method: 'POST' });
        localStorage.removeItem('auth_token');
        this.token = null;
        window.location.href = '/login';
    }

    // HR Functions
    async handleHRImport(event) {
        const file = event.target.files[0];
        if (!file) return;
        
        const formData = new FormData();
        formData.append('file', file);
        
        try {
            this.showToast('Importing employees...', 'info');
            const headers = this.getAuthHeaders();
            delete headers['Content-Type']; // Let browser set multipart/form-data boundary
            
            const response = await fetch('/api/hr/bulk_import', {
                method: 'POST',
                headers: headers,
                body: formData
            });
            
            const data = await response.json();
            if (data.status === 'success') {
                this.showToast(data.message, 'success');
                this.loadEmployees(); // Refresh employee list
            } else {
                this.showToast(data.message, 'error');
            }
        } catch (error) {
            this.showToast('Import failed: ' + error.message, 'error');
        }
        
        // Reset file input
        event.target.value = '';
    }

    openLeaveManagement() {
        this.toggleModal('leave-modal', true);
        this.loadLeaveRequests();
    }

    async loadLeaveRequests() {
        try {
            const statusFilter = document.getElementById('leave-status-filter')?.value || 'all';
            const response = await fetch(`/api/hr/leave_management?status=${statusFilter}&limit=50`, {
                headers: this.getAuthHeaders()
            });
            const data = await response.json();
            
            if (data.status === 'success') {
                this.renderLeaveRequests(data.data);
            } else {
                this.showToast('Failed to load leave requests', 'error');
            }
        } catch (error) {
            this.showToast('Error loading leave requests', 'error');
        }
    }

    renderLeaveRequests(leaves) {
        const container = document.getElementById('leave-list');
        if (!container) return;
        
        if (leaves.length === 0) {
            container.innerHTML = '<p style="text-align: center; color: var(--text-muted);">No leave requests found</p>';
            return;
        }
        
        let html = '<div style="overflow-x: auto;"><table style="width: 100%; border-collapse: collapse;">';
        html += '<thead><tr style="background: rgba(0,0,0,0.1);"><th>Employee</th><th>Type</th><th>Start Date</th><th>End Date</th><th>Status</th><th>Actions</th></tr></thead><tbody>';
        
        leaves.forEach(leave => {
            const statusColor = leave.status === 'approved' ? 'var(--success)' : 
                               leave.status === 'rejected' ? 'var(--danger)' : 'var(--warning)';
            
            html += `<tr style="border-bottom: 1px solid rgba(255,255,255,0.1);">
                <td>${leave.employee_name} (${leave.employee_role})</td>
                <td>${leave.leave_type}</td>
                <td>${leave.start_date}</td>
                <td>${leave.end_date}</td>
                <td><span style="color: ${statusColor}; font-weight: 600;">${leave.status}</span></td>
                <td>
                    <button class="btn btn-ghost" style="padding: 0.25rem 0.5rem; font-size: 0.8rem;" 
                            onclick="window.appInstance.updateLeaveStatus(${leave.id}, 'approved')">Approve</button>
                    <button class="btn btn-ghost" style="padding: 0.25rem 0.5rem; font-size: 0.8rem;" 
                            onclick="window.appInstance.updateLeaveStatus(${leave.id}, 'rejected')">Reject</button>
                </td>
            </tr>`;
        });
        
        html += '</tbody></table></div>';
        container.innerHTML = html;
    }

    async updateLeaveStatus(leaveId, status) {
        try {
            const response = await fetch('/api/hr/leave_management', {
                method: 'PUT',
                headers: this.getAuthHeaders(),
                body: JSON.stringify({ leave_id: leaveId, status: status })
            });
            
            const data = await response.json();
            if (data.status === 'success') {
                this.showToast(data.message, 'success');
                this.loadLeaveRequests(); // Refresh list
            } else {
                this.showToast(data.message, 'error');
            }
        } catch (error) {
            this.showToast('Error updating leave status', 'error');
        }
    }

    openEmployeeManagement() {
        this.toggleModal('employee-modal', true);
        this.loadEmployees();
    }

    async loadEmployees() {
        try {
            const response = await fetch('/api/admin/employees', {
                headers: this.getAuthHeaders()
            });
            const data = await response.json();
            
            if (data.status === 'success') {
                this.renderEmployees(data.data);
            } else {
                this.showToast('Failed to load employees', 'error');
            }
        } catch (error) {
            this.showToast('Error loading employees', 'error');
        }
    }

    renderEmployees(employees) {
        const container = document.getElementById('employee-list');
        if (!container) return;
        
        if (employees.length === 0) {
            container.innerHTML = '<p style="text-align: center; color: var(--text-muted);">No employees found</p>';
            return;
        }
        
        let html = '<div style="overflow-x: auto;"><table style="width: 100%; border-collapse: collapse;">';
        html += '<thead><tr style="background: rgba(0,0,0,0.1);"><th>Name</th><th>Email</th><th>Phone</th><th>Role</th><th>Salary</th><th>Actions</th></tr></thead><tbody>';
        
        employees.forEach(emp => {
            html += `<tr style="border-bottom: 1px solid rgba(255,255,255,0.1);">
                <td>${emp.username}</td>
                <td>${emp.email}</td>
                <td>${emp.phone || 'N/A'}</td>
                <td><span style="color: var(--info); font-weight: 600;">${emp.role}</span></td>
                <td>$${emp.salary || 0}</td>
                <td>
                    <button class="btn btn-ghost" style="padding: 0.25rem 0.5rem; font-size: 0.8rem;" 
                            onclick="window.appInstance.editEmployee(${emp.id})">Edit</button>
                </td>
            </tr>`;
        });
        
        html += '</tbody></table></div>';
        container.innerHTML = html;
    }

    editEmployee(empId) {
        this.showToast(`Edit employee functionality for ID: ${empId}`, 'info');
        // TODO: Implement employee edit modal
    }

    // Supervisor Functions
    openDepartmentSchedule() {
        this.toggleModal('dept-schedule-modal', true);
        this.loadDepartmentSchedule();
    }

    async loadDepartmentSchedule() {
        try {
            const response = await fetch('/api/supervisor/department_schedule', {
                headers: this.getAuthHeaders()
            });
            const data = await response.json();
            
            if (data.status === 'success') {
                this.renderDepartmentSchedule(data.data);
            } else {
                this.showToast('Failed to load department schedule', 'error');
            }
        } catch (error) {
            this.showToast('Error loading department schedule', 'error');
        }
    }

    renderDepartmentSchedule(schedules) {
        const container = document.getElementById('dept-schedule-list');
        if (!container) return;
        
        if (schedules.length === 0) {
            container.innerHTML = '<p style="text-align: center; color: var(--text-muted);">No department schedules found</p>';
            return;
        }
        
        let html = '<div style="overflow-x: auto;"><table style="width: 100%; border-collapse: collapse;">';
        html += '<thead><tr style="background: rgba(0,0,0,0.1);"><th>Employee</th><th>Date</th><th>Shift</th><th>Staff Assigned</th><th>Actions</th></tr></thead><tbody>';
        
        schedules.forEach(sched => {
            html += `<tr style="border-bottom: 1px solid rgba(255,255,255,0.1);">
                <td>${sched.employee_name} (${sched.employee_role})</td>
                <td>${sched.date}</td>
                <td>${sched.shift_type}</td>
                <td>${sched.assigned_staff || 1}</td>
                <td>
                    <button class="btn btn-ghost" style="padding: 0.25rem 0.5rem; font-size: 0.8rem;" 
                            onclick="window.appInstance.editSchedule(${sched.id})">Edit</button>
                </td>
            </tr>`;
        });
        
        html += '</tbody></table></div>';
        container.innerHTML = html;
    }

    editSchedule(scheduleId) {
        this.showToast(`Edit schedule functionality for ID: ${scheduleId}`, 'info');
        // TODO: Implement schedule edit modal
    }
}
