import React, { useEffect, useState } from 'react';
import { CheckCircle2, CheckSquare, Plus, Trash2 } from 'lucide-react';
import { api } from '../services/api';
import { useAuth } from '../context/AuthContext';
import { useLanguage } from '../context/LanguageContext';
import type { Shelf, Store, User } from '../types';
import { Badge, Button, Card, conditionVariant, EmptyState, formatDateTime, LoadingSpinner, Modal, Notice, PageHeader } from '../components/UI';

export const EmployeeTasksPage: React.FC = () => {
  const { user } = useAuth();
  const { t } = useLanguage();
  const [tasks, setTasks] = useState<any[]>([]);
  const [stores, setStores] = useState<Store[]>([]);
  const [shelves, setShelves] = useState<Shelf[]>([]);
  const [users, setUsers] = useState<User[]>([]);
  const [loading, setLoading] = useState(true);
  const [showAdd, setShowAdd] = useState(false);
  const [error, setError] = useState('');
  const [completeTask, setCompleteTask] = useState<any | null>(null);
  const [resolutionNote, setResolutionNote] = useState('');
  const [form, setForm] = useState({
    store_id: 0, shelf_id: 0, assigned_to_id: 0, title: '', description: '', priority: 'Medium',
  });

  const load = async () => {
    setLoading(true);
    try {
      const promises: Promise<any>[] = [
        api.get('/api/tasks'),
        api.get<Store[]>('/api/stores'),
        api.get<Shelf[]>('/api/stores/shelves'),
      ];
      if (user?.role === 'admin') {
        promises.push(api.get<User[]>('/api/users'));
      }
      const [t, st, sh, u] = await Promise.all(promises);
      setTasks(t);
      setStores(st);
      setShelves(sh);
      setUsers(u || []);
      if (st.length > 0 && !form.store_id) setForm((f) => ({ ...f, store_id: st[0].id }));
    } catch (e: any) {
      setError(e.message);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    load();
  }, [user?.role]);

  const handleAdd = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      await api.post('/api/tasks', {
        ...form,
        shelf_id: form.shelf_id || null,
        assigned_to_id: form.assigned_to_id || null,
      });
      setShowAdd(false);
      setForm({ store_id: stores[0]?.id || 0, shelf_id: 0, assigned_to_id: 0, title: '', description: '', priority: 'Medium' });
      load();
    } catch (err: any) {
      setError(err.message);
    }
  };

  const setStatus = async (id: number, status: string, note?: string) => {
    try {
      await api.put(`/api/tasks/${id}`, {
        status,
        ...(note && note.trim() ? { resolution_note: note.trim() } : {}),
      });
      setCompleteTask(null);
      setResolutionNote('');
      window.dispatchEvent(new CustomEvent('rs:notifications-updated'));
      load();
    } catch (err: any) {
      setError(err.message);
    }
  };

  const removeTask = async (id: number) => {
    if (!confirm('Delete this task?')) return;
    try {
      await api.del(`/api/tasks/${id}`);
      load();
    } catch (err: any) {
      setError(err.message);
    }
  };

  return (
    <div>
      <PageHeader
        title={t('page.tasks.title')}
        subtitle="Track shelf inspections, restocking runs, and alert-driven staff assignments."
        actions={user?.role === 'admin' && <Button onClick={() => setShowAdd(true)}><Plus className="w-4 h-4" /> Assign Task</Button>}
      />
      {error && <Notice variant="error" className="mb-4">{error}</Notice>}
      <Card>
        {loading ? (
          <LoadingSpinner />
        ) : tasks.length === 0 ? (
          <EmptyState icon={<CheckSquare className="w-6 h-6" />} title="No tasks assigned" description="Create a new task or wait for critical alerts to auto-generate tasks." />
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-xs text-left">
              <thead className="bg-slate-50 text-slate-600 border-b border-slate-200">
                <tr>
                  <th className="px-4 py-3">Task</th>
                  <th className="px-4 py-3">Assigned To</th>
                  <th className="px-4 py-3">Shelf</th>
                  <th className="px-4 py-3">Priority</th>
                  <th className="px-4 py-3">Due</th>
                  <th className="px-4 py-3">Status</th>
                  <th className="px-4 py-3 text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {tasks.map((t) => (
                  <tr key={t.id} className="hover:bg-slate-50">
                    <td className="px-4 py-3">
                      <p className="font-semibold text-slate-900">{t.title}</p>
                      <p className="text-[11px] text-slate-500">{t.description}</p>
                    </td>
                    <td className="px-4 py-3 text-slate-700">{t.assigned_to_name}</td>
                    <td className="px-4 py-3 text-slate-600">{t.shelf_name || '—'}</td>
                    <td className="px-4 py-3"><Badge variant={conditionVariant(t.priority)}>{t.priority}</Badge></td>
                    <td className="px-4 py-3 text-slate-500">{formatDateTime(t.due_date)}</td>
                    <td className="px-4 py-3"><Badge variant={conditionVariant(t.status)}>{t.status.replace('_', ' ')}</Badge></td>
                    <td className="px-4 py-3 text-right whitespace-nowrap space-x-1">
                      {t.status !== 'completed' && (
                        <>
                          {t.status === 'pending' && (
                            <Button size="sm" variant="secondary" onClick={() => setStatus(t.id, 'in_progress')}>Start</Button>
                          )}
                          <Button size="sm" onClick={() => { setCompleteTask(t); setResolutionNote(''); }}>
                            <CheckCircle2 className="w-3.5 h-3.5" /> Complete
                          </Button>
                        </>
                      )}
                      {user?.role === 'admin' && (
                        <Button size="sm" variant="ghost" onClick={() => removeTask(t.id)} title="Delete task">
                          <Trash2 className="w-3.5 h-3.5 text-rose-500" />
                        </Button>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>

      <Modal open={showAdd} onClose={() => setShowAdd(false)} title="Assign Employee Task">
        <form onSubmit={handleAdd} className="space-y-3">
          <div>
            <label className="block text-xs font-medium text-slate-700 mb-1">Task Title *</label>
            <input required value={form.title} onChange={(e) => setForm({ ...form, title: e.target.value })} className="w-full px-3 py-2 text-sm border border-slate-300 rounded-lg" />
          </div>
          <div>
            <label className="block text-xs font-medium text-slate-700 mb-1">Description</label>
            <textarea rows={2} value={form.description} onChange={(e) => setForm({ ...form, description: e.target.value })} className="w-full px-3 py-2 text-sm border border-slate-300 rounded-lg" />
          </div>
          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="block text-xs font-medium text-slate-700 mb-1">Store</label>
              <select value={form.store_id} onChange={(e) => setForm({ ...form, store_id: Number(e.target.value), shelf_id: 0 })} className="w-full px-3 py-2 text-sm border border-slate-300 rounded-lg">
                {stores.map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}
              </select>
            </div>
            <div>
              <label className="block text-xs font-medium text-slate-700 mb-1">Shelf</label>
              <select value={form.shelf_id} onChange={(e) => setForm({ ...form, shelf_id: Number(e.target.value) })} className="w-full px-3 py-2 text-sm border border-slate-300 rounded-lg">
                <option value={0}>General</option>
                {shelves.filter((s) => s.store_id === form.store_id).map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}
              </select>
            </div>
          </div>
          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="block text-xs font-medium text-slate-700 mb-1">Assign To</label>
              <select value={form.assigned_to_id} onChange={(e) => setForm({ ...form, assigned_to_id: Number(e.target.value) })} className="w-full px-3 py-2 text-sm border border-slate-300 rounded-lg">
                <option value={0}>Unassigned</option>
                {users.map((u) => <option key={u.id} value={u.id}>{u.full_name} ({u.role})</option>)}
              </select>
            </div>
            <div>
              <label className="block text-xs font-medium text-slate-700 mb-1">Priority</label>
              <select value={form.priority} onChange={(e) => setForm({ ...form, priority: e.target.value })} className="w-full px-3 py-2 text-sm border border-slate-300 rounded-lg">
                <option value="High">High</option>
                <option value="Medium">Medium</option>
                <option value="Low">Low</option>
              </select>
            </div>
          </div>
          <div className="flex justify-end gap-2 pt-2">
            <Button type="button" variant="secondary" onClick={() => setShowAdd(false)}>Cancel</Button>
            <Button type="submit">Create Task</Button>
          </div>
        </form>
      </Modal>

      <Modal open={Boolean(completeTask)} onClose={() => setCompleteTask(null)} title="Complete Task">
        {completeTask && (
          <form
            onSubmit={(e) => {
              e.preventDefault();
              setStatus(completeTask.id, 'completed', resolutionNote);
            }}
            className="space-y-3"
          >
            <div className="rounded-lg bg-slate-50 p-3 text-xs">
              <p className="font-semibold text-slate-900">{completeTask.title}</p>
              <p className="text-slate-500 mt-0.5">{completeTask.shelf_name || 'General Store'}</p>
            </div>
            <div>
              <label className="block text-xs font-medium text-slate-700 mb-1">Resolution Note (Optional)</label>
              <textarea
                rows={3}
                value={resolutionNote}
                onChange={(e) => setResolutionNote(e.target.value)}
                placeholder="Add a short note on what was fixed or restocked..."
                className="w-full px-3 py-2 text-sm border border-slate-300 rounded-lg"
              />
            </div>
            <div className="flex justify-end gap-2 pt-1">
              <Button type="button" variant="secondary" onClick={() => setCompleteTask(null)}>Cancel</Button>
              <Button type="submit"><CheckCircle2 className="w-3.5 h-3.5" /> Mark Completed</Button>
            </div>
          </form>
        )}
      </Modal>
    </div>
  );
};
