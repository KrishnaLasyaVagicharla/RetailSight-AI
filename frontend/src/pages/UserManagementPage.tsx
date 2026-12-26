import React, { useEffect, useState } from 'react';
import { Edit3, Plus, Trash2 } from 'lucide-react';
import { api } from '../services/api';
import { useAuth } from '../context/AuthContext';
import { useLanguage } from '../context/LanguageContext';
import type { Store, User } from '../types';
import { Badge, Button, Card, formatDateTime, Modal, Notice, PageHeader } from '../components/UI';
import { PasswordInput } from '../components/PasswordInput';

export const UserManagementPage: React.FC = () => {
  const { user: currentUser } = useAuth();
  const { t } = useLanguage();
  const [users, setUsers] = useState<User[]>([]);
  const [stores, setStores] = useState<Store[]>([]);
  const [showAdd, setShowAdd] = useState(false);
  const [editing, setEditing] = useState<User | null>(null);
  const [form, setForm] = useState({ email: '', full_name: '', password: '', role: 'employee', store_id: 0, preferred_language: 'en' });
  const [editForm, setEditForm] = useState({ full_name: '', role: 'employee', store_id: 0, preferred_language: 'en', is_active: true });
  const [error, setError] = useState('');

  const load = async () => {
    try {
      const [u, st] = await Promise.all([
        api.get<User[]>('/api/users'),
        api.get<Store[]>('/api/stores'),
      ]);
      setUsers(u);
      setStores(st);
    } catch (e: any) {
      setError(e.message);
    }
  };

  useEffect(() => {
    load();
  }, []);

  const handleAdd = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      await api.post('/api/users', { ...form, store_id: form.store_id || null });
      setShowAdd(false);
      setForm({ email: '', full_name: '', password: '', role: 'employee', store_id: 0, preferred_language: 'en' });
      load();
    } catch (err: any) {
      setError(err.message);
    }
  };

  const openEdit = (u: User) => {
    setEditing(u);
    setEditForm({
      full_name: u.full_name,
      role: u.role,
      store_id: u.store_id || 0,
      preferred_language: u.preferred_language || 'en',
      is_active: u.is_active,
    });
  };

  const handleEdit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!editing) return;
    try {
      await api.put(`/api/users/${editing.id}`, {
        ...editForm,
        store_id: editForm.store_id || null,
      });
      setEditing(null);
      load();
    } catch (err: any) {
      setError(err.message);
    }
  };

  const remove = async (id: number) => {
    if (!confirm('Delete this user account?')) return;
    try {
      await api.del(`/api/users/${id}`);
      load();
    } catch (err: any) {
      setError(err.message);
    }
  };

  return (
    <div>
      <PageHeader
        title={t('page.users.title')}
        subtitle="Manage administrator and store employee accounts and store assignments."
        actions={<Button onClick={() => setShowAdd(true)}><Plus className="w-4 h-4" /> Create User</Button>}
      />
      {error && <Notice variant="error" className="mb-4">{error}</Notice>}
      <Card>
        <div className="overflow-x-auto">
          <table className="w-full text-xs text-left">
            <thead className="bg-slate-50 text-slate-600 border-b border-slate-200">
              <tr>
                <th className="px-4 py-3">Name</th>
                <th className="px-4 py-3">Email</th>
                <th className="px-4 py-3">Role</th>
                <th className="px-4 py-3">Assigned Store</th>
                <th className="px-4 py-3">Language</th>
                <th className="px-4 py-3">Created</th>
                <th className="px-4 py-3 text-right">Action</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {users.map((u) => (
                <tr key={u.id}>
                  <td className="px-4 py-3 font-semibold text-slate-900">{u.full_name}</td>
                  <td className="px-4 py-3 text-slate-600">{u.email}</td>
                  <td className="px-4 py-3"><Badge variant={u.role === 'admin' ? 'teal' : 'blue'}>{u.role}</Badge></td>
                  <td className="px-4 py-3 text-slate-600">{u.store_name || 'All / Unassigned'}</td>
                  <td className="px-4 py-3 uppercase">{u.preferred_language}</td>
                  <td className="px-4 py-3 text-slate-500">{formatDateTime(u.created_at)}</td>
                  <td className="px-4 py-3 text-right whitespace-nowrap space-x-1">
                    <Button variant="secondary" size="sm" onClick={() => openEdit(u)}>
                      <Edit3 className="w-3.5 h-3.5" /> Edit
                    </Button>
                    {u.id !== currentUser?.id && (
                      <Button variant="ghost" size="sm" onClick={() => remove(u.id)}>
                        <Trash2 className="w-4 h-4 text-rose-500" />
                      </Button>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>

      <Modal open={showAdd} onClose={() => setShowAdd(false)} title="Create User Account">
        <form onSubmit={handleAdd} className="space-y-3">
          <div><label className="block text-xs font-medium mb-1">Full Name *</label><input required value={form.full_name} onChange={(e) => setForm({ ...form, full_name: e.target.value })} className="w-full px-3 py-2 text-sm border border-slate-300 rounded-lg" /></div>
          <div><label className="block text-xs font-medium mb-1">Email *</label><input type="email" required value={form.email} onChange={(e) => setForm({ ...form, email: e.target.value })} className="w-full px-3 py-2 text-sm border border-slate-300 rounded-lg" /></div>
          <div>
            <label className="block text-xs font-medium mb-1">Password *</label>
            <PasswordInput required minLength={6} value={form.password} onChange={(e) => setForm({ ...form, password: e.target.value })} autoComplete="new-password" />
          </div>
          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="block text-xs font-medium mb-1">Role</label>
              <select value={form.role} onChange={(e) => setForm({ ...form, role: e.target.value })} className="w-full px-3 py-2 text-sm border border-slate-300 rounded-lg">
                <option value="employee">Employee</option>
                <option value="admin">Administrator</option>
              </select>
            </div>
            <div>
              <label className="block text-xs font-medium mb-1">Store</label>
              <select value={form.store_id} onChange={(e) => setForm({ ...form, store_id: Number(e.target.value) })} className="w-full px-3 py-2 text-sm border border-slate-300 rounded-lg">
                <option value={0}>Unassigned</option>
                {stores.map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}
              </select>
            </div>
          </div>
          <div className="flex justify-end gap-2"><Button type="button" variant="secondary" onClick={() => setShowAdd(false)}>Cancel</Button><Button type="submit">Create User</Button></div>
        </form>
      </Modal>
      <Modal open={!!editing} onClose={() => setEditing(null)} title={`Edit User — ${editing?.email}`}>
        <form onSubmit={handleEdit} className="space-y-3">
          <div><label className="block text-xs font-medium mb-1">Full Name *</label><input required value={editForm.full_name} onChange={(e) => setEditForm({ ...editForm, full_name: e.target.value })} className="w-full px-3 py-2 text-sm border border-slate-300 rounded-lg" /></div>
          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="block text-xs font-medium mb-1">Role</label>
              <select value={editForm.role} onChange={(e) => setEditForm({ ...editForm, role: e.target.value })} className="w-full px-3 py-2 text-sm border border-slate-300 rounded-lg">
                <option value="employee">Employee</option>
                <option value="admin">Administrator</option>
              </select>
            </div>
            <div>
              <label className="block text-xs font-medium mb-1">Assigned Store</label>
              <select value={editForm.store_id} onChange={(e) => setEditForm({ ...editForm, store_id: Number(e.target.value) })} className="w-full px-3 py-2 text-sm border border-slate-300 rounded-lg">
                <option value={0}>Unassigned</option>
                {stores.map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}
              </select>
            </div>
          </div>
          <div className="grid grid-cols-2 gap-3 items-center">
            <div>
              <label className="block text-xs font-medium mb-1">Language</label>
              <select value={editForm.preferred_language} onChange={(e) => setEditForm({ ...editForm, preferred_language: e.target.value })} className="w-full px-3 py-2 text-sm border border-slate-300 rounded-lg">
                <option value="en">English</option>
                <option value="hi">Hindi</option>
                <option value="te">Telugu</option>
              </select>
            </div>
            <label className="flex items-center gap-2 text-xs text-slate-700 pt-5">
              <input type="checkbox" checked={editForm.is_active} onChange={(e) => setEditForm({ ...editForm, is_active: e.target.checked })} />
              Account Active
            </label>
          </div>
          <div className="flex justify-end gap-2"><Button type="button" variant="secondary" onClick={() => setEditing(null)}>Cancel</Button><Button type="submit">Save Changes</Button></div>
        </form>
      </Modal>
    </div>
  );
};
