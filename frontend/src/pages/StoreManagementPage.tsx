import React, { useEffect, useState } from 'react';
import { Edit3, Layers, Plus, Store as StoreIcon, Trash2, Upload } from 'lucide-react';
import { api } from '../services/api';
import { useLanguage } from '../context/LanguageContext';
import type { Product, Shelf, Store } from '../types';
import { Badge, Button, Card, CardHeader, conditionVariant, Modal, Notice, PageHeader } from '../components/UI';

export const StoreManagementPage: React.FC = () => {
  const { t } = useLanguage();
  const [stores, setStores] = useState<Store[]>([]);
  const [shelves, setShelves] = useState<Shelf[]>([]);
  const [products, setProducts] = useState<Product[]>([]);
  const [showStoreModal, setShowStoreModal] = useState(false);
  const [editStore, setEditStore] = useState<Store | null>(null);
  const [showShelfModal, setShowShelfModal] = useState(false);
  const [editShelf, setEditShelf] = useState<Shelf | null>(null);
  const [mappingShelf, setMappingShelf] = useState<Shelf | null>(null);
  const [mappings, setMappings] = useState<any[]>([]);
  const [mapForm, setMapForm] = useState({ product_id: 0, expected_quantity: 10, position_zone: 'Middle' });

  const [storeForm, setStoreForm] = useState({ name: '', code: '', address: '', city: '', manager_name: '' });
  const [shelfForm, setShelfForm] = useState({ store_id: 0, name: '', code: '', aisle: '', section: '', capacity: 30 });
  const [error, setError] = useState('');

  const load = async () => {
    try {
      const [st, sh, prods] = await Promise.all([
        api.get<Store[]>('/api/stores'),
        api.get<Shelf[]>('/api/stores/shelves'),
        api.get<Product[]>('/api/products'),
      ]);
      setStores(st);
      setShelves(sh);
      setProducts(prods);
      if (st.length > 0 && !shelfForm.store_id) setShelfForm((f) => ({ ...f, store_id: st[0].id }));
      if (prods.length > 0 && !mapForm.product_id) setMapForm((f) => ({ ...f, product_id: prods[0].id }));
    } catch (e: any) {
      setError(e.message);
    }
  };

  useEffect(() => {
    load();
  }, []);

  const openAddStore = () => {
    setEditStore(null);
    setStoreForm({ name: '', code: '', address: '', city: '', manager_name: '' });
    setShowStoreModal(true);
  };

  const openEditStore = (st: Store) => {
    setEditStore(st);
    setStoreForm({ name: st.name, code: st.code, address: st.address, city: st.city, manager_name: st.manager_name });
    setShowStoreModal(true);
  };

  const saveStore = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      if (editStore) {
        await api.put(`/api/stores/${editStore.id}`, {
          name: storeForm.name, address: storeForm.address, city: storeForm.city, manager_name: storeForm.manager_name,
        });
      } else {
        await api.post('/api/stores', storeForm);
      }
      setShowStoreModal(false);
      load();
    } catch (err: any) {
      setError(err.message);
    }
  };

  const openAddShelf = () => {
    setEditShelf(null);
    setShelfForm({ store_id: stores[0]?.id || 0, name: '', code: '', aisle: '', section: '', capacity: 30 });
    setShowShelfModal(true);
  };

  const openEditShelf = (sh: Shelf) => {
    setEditShelf(sh);
    setShelfForm({ store_id: sh.store_id, name: sh.name, code: sh.code, aisle: sh.aisle, section: sh.section, capacity: sh.capacity });
    setShowShelfModal(true);
  };

  const saveShelf = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      if (editShelf) {
        await api.put(`/api/stores/shelves/${editShelf.id}`, {
          name: shelfForm.name, aisle: shelfForm.aisle, section: shelfForm.section, capacity: shelfForm.capacity,
        });
      } else {
        await api.post('/api/stores/shelves', shelfForm);
      }
      setShowShelfModal(false);
      load();
    } catch (err: any) {
      setError(err.message);
    }
  };

  const deleteShelf = async (id: number) => {
    if (!confirm('Delete this shelf and its mappings?')) return;
    try {
      await api.del(`/api/stores/shelves/${id}`);
      load();
    } catch (err: any) {
      setError(err.message);
    }
  };

  const openMappings = async (sh: Shelf) => {
    setMappingShelf(sh);
    try {
      setMappings(await api.get(`/api/stores/shelves/${sh.id}/mappings`));
    } catch (err: any) {
      setError(err.message);
    }
  };

  const addMapping = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!mappingShelf) return;
    try {
      await api.post('/api/stores/mappings', { shelf_id: mappingShelf.id, ...mapForm });
      setMappings(await api.get(`/api/stores/shelves/${mappingShelf.id}/mappings`));
    } catch (err: any) {
      setError(err.message);
    }
  };

  const deleteMapping = async (id: number) => {
    if (!mappingShelf) return;
    try {
      await api.del(`/api/stores/mappings/${id}`);
      setMappings(await api.get(`/api/stores/shelves/${mappingShelf.id}/mappings`));
    } catch (err: any) {
      setError(err.message);
    }
  };

  const uploadRefImage = async (shelfId: number, file: File) => {
    try {
      const fd = new FormData();
      fd.append('file', file);
      await api.post(`/api/stores/shelves/${shelfId}/reference-image`, fd);
      load();
    } catch (err: any) {
      setError(err.message);
    }
  };

  const deleteStore = async (id: number) => {
    if (!confirm('Delete this store and all its shelves?')) return;
    try {
      await api.del(`/api/stores/${id}`);
      load();
    } catch (err: any) {
      setError(err.message);
    }
  };

  return (
    <div>
      <PageHeader
        title={t('page.stores.title')}
        subtitle="Register store locations, shelves, shelf-product mappings, and baseline reference images."
        actions={
          <>
            <Button variant="secondary" onClick={openAddShelf}><Plus className="w-4 h-4" /> Register Shelf</Button>
            <Button onClick={openAddStore}><Plus className="w-4 h-4" /> Add Store</Button>
          </>
        }
      />
      {error && <Notice variant="error" className="mb-4">{error}</Notice>}

      <div className="grid md:grid-cols-2 gap-5 mb-6">
        {stores.map((st) => (
          <Card key={st.id} className="p-5">
            <div className="flex items-start justify-between gap-2">
              <div className="flex items-center gap-3">
                <div className="w-10 h-10 rounded-xl bg-teal-50 text-teal-600 flex items-center justify-center">
                  <StoreIcon className="w-5 h-5" />
                </div>
                <div>
                  <h3 className="text-sm font-bold text-slate-900">{st.name}</h3>
                  <p className="text-xs text-slate-500">{st.code} &bull; {st.city || '—'}</p>
                </div>
              </div>
              <div className="flex gap-1">
                <Button variant="ghost" size="sm" onClick={() => openEditStore(st)} title="Edit store"><Edit3 className="w-4 h-4 text-slate-600" /></Button>
                <Button variant="ghost" size="sm" onClick={() => deleteStore(st.id)} title="Delete store"><Trash2 className="w-4 h-4 text-rose-500" /></Button>
              </div>
            </div>
            <p className="text-xs text-slate-600 mt-3">{st.address || 'No address set'}</p>
            <div className="mt-3 pt-3 border-t border-slate-100 flex flex-wrap gap-3 text-xs text-slate-600">
              <span>Manager: <b>{st.manager_name || '—'}</b></span>
              <span>Shelves: <b>{st.shelf_count}</b></span>
              <span>Employees: <b>{st.employee_count}</b></span>
            </div>
          </Card>
        ))}
      </div>

      <Card>
        <CardHeader title="Registered Shelves" subtitle="Manage reference images and expected shelf-product mappings" />
        <div className="overflow-x-auto">
          <table className="w-full text-xs text-left">
            <thead className="bg-slate-50 text-slate-600 border-b border-slate-200">
              <tr>
                <th className="px-4 py-3">Shelf</th>
                <th className="px-4 py-3">Code</th>
                <th className="px-4 py-3">Aisle / Section</th>
                <th className="px-4 py-3">Capacity</th>
                <th className="px-4 py-3">Condition</th>
                <th className="px-4 py-3">Reference Image</th>
                <th className="px-4 py-3 text-right">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {shelves.map((sh) => (
                <tr key={sh.id}>
                  <td className="px-4 py-3 font-semibold text-slate-900">{sh.name}</td>
                  <td className="px-4 py-3 font-mono">{sh.code}</td>
                  <td className="px-4 py-3 text-slate-600">{sh.aisle} / {sh.section}</td>
                  <td className="px-4 py-3">{sh.capacity}</td>
                  <td className="px-4 py-3"><Badge variant={conditionVariant(sh.condition_status)}>{sh.condition_status}</Badge></td>
                  <td className="px-4 py-3">
                    <div className="flex items-center gap-2">
                      {sh.reference_image_path && (
                        <img src={sh.reference_image_path} alt="ref" className="w-12 h-8 object-cover rounded border border-slate-200" />
                      )}
                      <label className="inline-flex items-center gap-1 px-2.5 py-1 rounded-md border border-slate-200 hover:bg-slate-50 text-[11px] font-medium cursor-pointer">
                        <Upload className="w-3 h-3" /> {sh.reference_image_path ? 'Replace' : 'Upload'}
                        <input type="file" accept="image/*" className="hidden" onChange={(e) => e.target.files?.[0] && uploadRefImage(sh.id, e.target.files[0])} />
                      </label>
                    </div>
                  </td>
                  <td className="px-4 py-3 text-right whitespace-nowrap space-x-1">
                    <Button variant="secondary" size="sm" onClick={() => openMappings(sh)}>
                      <Layers className="w-3.5 h-3.5" /> Mappings
                    </Button>
                    <Button variant="ghost" size="sm" onClick={() => openEditShelf(sh)} title="Edit shelf"><Edit3 className="w-3.5 h-3.5 text-slate-600" /></Button>
                    <Button variant="ghost" size="sm" onClick={() => deleteShelf(sh.id)} title="Delete shelf"><Trash2 className="w-3.5 h-3.5 text-rose-500" /></Button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>

      <Modal open={showStoreModal} onClose={() => setShowStoreModal(false)} title={editStore ? `Edit Store — ${editStore.code}` : 'Add Store Location'}>
        <form onSubmit={saveStore} className="space-y-3">
          <div className="grid grid-cols-2 gap-3">
            <div><label className="block text-xs font-medium mb-1">Store Name *</label><input required value={storeForm.name} onChange={(e) => setStoreForm({ ...storeForm, name: e.target.value })} className="w-full px-3 py-2 text-sm border border-slate-300 rounded-lg" /></div>
            <div><label className="block text-xs font-medium mb-1">Code *</label><input required disabled={!!editStore} value={storeForm.code} onChange={(e) => setStoreForm({ ...storeForm, code: e.target.value })} placeholder="HYD-03" className="w-full px-3 py-2 text-sm border border-slate-300 rounded-lg disabled:bg-slate-100" /></div>
          </div>
          <div className="grid grid-cols-2 gap-3">
            <div><label className="block text-xs font-medium mb-1">City</label><input value={storeForm.city} onChange={(e) => setStoreForm({ ...storeForm, city: e.target.value })} className="w-full px-3 py-2 text-sm border border-slate-300 rounded-lg" /></div>
            <div><label className="block text-xs font-medium mb-1">Manager Name</label><input value={storeForm.manager_name} onChange={(e) => setStoreForm({ ...storeForm, manager_name: e.target.value })} className="w-full px-3 py-2 text-sm border border-slate-300 rounded-lg" /></div>
          </div>
          <div><label className="block text-xs font-medium mb-1">Address</label><input value={storeForm.address} onChange={(e) => setStoreForm({ ...storeForm, address: e.target.value })} className="w-full px-3 py-2 text-sm border border-slate-300 rounded-lg" /></div>
          <div className="flex justify-end gap-2"><Button type="button" variant="secondary" onClick={() => setShowStoreModal(false)}>Cancel</Button><Button type="submit">{editStore ? 'Update Store' : 'Save Store'}</Button></div>
        </form>
      </Modal>

      <Modal open={showShelfModal} onClose={() => setShowShelfModal(false)} title={editShelf ? `Edit Shelf — ${editShelf.code}` : 'Register Shelf'}>
        <form onSubmit={saveShelf} className="space-y-3">
          {!editShelf && (
            <div>
              <label className="block text-xs font-medium mb-1">Store *</label>
              <select value={shelfForm.store_id} onChange={(e) => setShelfForm({ ...shelfForm, store_id: Number(e.target.value) })} className="w-full px-3 py-2 text-sm border border-slate-300 rounded-lg">
                {stores.map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}
              </select>
            </div>
          )}
          <div className="grid grid-cols-2 gap-3">
            <div><label className="block text-xs font-medium mb-1">Shelf Name *</label><input required value={shelfForm.name} onChange={(e) => setShelfForm({ ...shelfForm, name: e.target.value })} className="w-full px-3 py-2 text-sm border border-slate-300 rounded-lg" /></div>
            <div><label className="block text-xs font-medium mb-1">Code *</label><input required disabled={!!editShelf} value={shelfForm.code} onChange={(e) => setShelfForm({ ...shelfForm, code: e.target.value })} placeholder="A4-BEV" className="w-full px-3 py-2 text-sm border border-slate-300 rounded-lg disabled:bg-slate-100" /></div>
          </div>
          <div className="grid grid-cols-3 gap-3">
            <div><label className="block text-xs font-medium mb-1">Aisle</label><input value={shelfForm.aisle} onChange={(e) => setShelfForm({ ...shelfForm, aisle: e.target.value })} className="w-full px-3 py-2 text-sm border border-slate-300 rounded-lg" /></div>
            <div><label className="block text-xs font-medium mb-1">Section</label><input value={shelfForm.section} onChange={(e) => setShelfForm({ ...shelfForm, section: e.target.value })} className="w-full px-3 py-2 text-sm border border-slate-300 rounded-lg" /></div>
            <div><label className="block text-xs font-medium mb-1">Capacity</label><input type="number" value={shelfForm.capacity} onChange={(e) => setShelfForm({ ...shelfForm, capacity: Number(e.target.value) })} className="w-full px-3 py-2 text-sm border border-slate-300 rounded-lg" /></div>
          </div>
          <div className="flex justify-end gap-2"><Button type="button" variant="secondary" onClick={() => setShowShelfModal(false)}>Cancel</Button><Button type="submit">{editShelf ? 'Update Shelf' : 'Save Shelf'}</Button></div>
        </form>
      </Modal>

      <Modal open={!!mappingShelf} onClose={() => setMappingShelf(null)} title={`Shelf-Product Mappings — ${mappingShelf?.name}`} maxWidth="max-w-xl">
        <form onSubmit={addMapping} className="grid sm:grid-cols-4 gap-2 items-end mb-4 pb-4 border-b border-slate-100">
          <div className="sm:col-span-2">
            <label className="block text-xs font-medium mb-1">Product</label>
            <select value={mapForm.product_id} onChange={(e) => setMapForm({ ...mapForm, product_id: Number(e.target.value) })} className="w-full px-2.5 py-2 text-xs border border-slate-300 rounded-lg">
              {products.map((p) => <option key={p.id} value={p.id}>{p.name} ({p.category})</option>)}
            </select>
          </div>
          <div>
            <label className="block text-xs font-medium mb-1">Expected Qty</label>
            <input type="number" min={1} value={mapForm.expected_quantity} onChange={(e) => setMapForm({ ...mapForm, expected_quantity: Number(e.target.value) })} className="w-full px-2.5 py-2 text-xs border border-slate-300 rounded-lg" />
          </div>
          <Button type="submit" size="sm">Assign</Button>
        </form>
        <div className="space-y-2">
          {mappings.length === 0 ? (
            <p className="text-xs text-slate-500 text-center py-4">No products mapped to this shelf yet.</p>
          ) : (
            mappings.map((m) => (
              <div key={m.id} className="flex items-center justify-between px-3 py-2 rounded-lg bg-slate-50 border border-slate-200 text-xs">
                <div>
                  <p className="font-semibold text-slate-900">{m.product_name}</p>
                  <p className="text-[11px] text-slate-500">{m.product_category} &bull; Expected: {m.expected_quantity} &bull; Zone: {m.position_zone}</p>
                </div>
                <Button variant="ghost" size="sm" onClick={() => deleteMapping(m.id)}>
                  <Trash2 className="w-3.5 h-3.5 text-rose-500" />
                </Button>
              </div>
            ))
          )}
        </div>
      </Modal>
    </div>
  );
};
