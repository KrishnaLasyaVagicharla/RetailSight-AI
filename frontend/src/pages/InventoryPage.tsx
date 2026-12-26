import React, { useEffect, useMemo, useState } from 'react';
import { ArrowUpDown, Edit3, Plus, Search, SlidersHorizontal, Trash2 } from 'lucide-react';
import { api } from '../services/api';
import { useAuth } from '../context/AuthContext';
import { useLanguage } from '../context/LanguageContext';
import type { InventoryItem, Shelf, Store } from '../types';
import { Badge, Button, Card, conditionVariant, EmptyState, LoadingSpinner, Modal, Notice, PageHeader } from '../components/UI';

const PAGE_SIZE = 10;

export const InventoryPage: React.FC = () => {
  const { user } = useAuth();
  const { t } = useLanguage();
  const [items, setItems] = useState<InventoryItem[]>([]);
  const [stores, setStores] = useState<Store[]>([]);
  const [shelves, setShelves] = useState<Shelf[]>([]);
  const [categories, setCategories] = useState<string[]>([]);
  const [loading, setLoading] = useState(true);
  const [search, setSearch] = useState('');
  const [category, setCategory] = useState('all');
  const [statusFilter, setStatusFilter] = useState('all');
  const [sortBy, setSortBy] = useState<'product_name' | 'registered_quantity' | 'estimated_visible_quantity' | 'price'>('product_name');
  const [sortAsc, setSortAsc] = useState(true);
  const [page, setPage] = useState(1);
  const [error, setError] = useState('');

  // Add Product Modal
  const [showAdd, setShowAdd] = useState(false);
  const [newProd, setNewProd] = useState({
    sku: '', barcode: '', name: '', brand: '', category: 'Biscuits',
    description: '', price: 0, unit: 'pack', min_stock_threshold: 10,
    initial_quantity: 20, store_id: 0, shelf_id: 0,
  });

  // Edit Product Modal
  const [editItem, setEditItem] = useState<InventoryItem | null>(null);
  const [editForm, setEditForm] = useState({
    barcode: '', name: '', brand: '', category: '', price: 0, unit: 'unit', min_stock_threshold: 10,
  });

  // Adjust Modal
  const [adjustItem, setAdjustItem] = useState<InventoryItem | null>(null);
  const [qtyChange, setQtyChange] = useState(0);
  const [txnType, setTxnType] = useState('restock');
  const [visibleOverride, setVisibleOverride] = useState<string>('');
  const [adjustNotes, setAdjustNotes] = useState('');

  const loadData = async () => {
    setLoading(true);
    try {
      const params = new URLSearchParams();
      if (search.trim()) params.set('search', search.trim());
      if (category !== 'all') params.set('category', category);
      if (statusFilter !== 'all') params.set('status', statusFilter);
      const [inv, st, sh, cats] = await Promise.all([
        api.get<InventoryItem[]>(`/api/inventory?${params.toString()}`),
        api.get<Store[]>('/api/stores'),
        api.get<Shelf[]>('/api/stores/shelves'),
        api.get<string[]>('/api/products/categories'),
      ]);
      setItems(inv);
      setStores(st);
      setShelves(sh);
      setCategories(cats);
      setPage(1);
      if (st.length > 0 && !newProd.store_id) {
        setNewProd((p) => ({ ...p, store_id: st[0].id }));
      }
    } catch (e: any) {
      setError(e.message);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadData();
  }, [category, statusFilter]);

  const sortedItems = useMemo(() => {
    const copy = [...items];
    copy.sort((a, b) => {
      const va = a[sortBy];
      const vb = b[sortBy];
      if (typeof va === 'number' && typeof vb === 'number') return sortAsc ? va - vb : vb - va;
      return sortAsc ? String(va).localeCompare(String(vb)) : String(vb).localeCompare(String(va));
    });
    return copy;
  }, [items, sortBy, sortAsc]);

  const totalPages = Math.max(1, Math.ceil(sortedItems.length / PAGE_SIZE));
  const pagedItems = sortedItems.slice((page - 1) * PAGE_SIZE, page * PAGE_SIZE);

  const toggleSort = (col: typeof sortBy) => {
    if (sortBy === col) setSortAsc(!sortAsc);
    else { setSortBy(col); setSortAsc(true); }
  };

  const handleAddProduct = async (e: React.FormEvent) => {
    e.preventDefault();
    setError('');
    try {
      await api.post('/api/products', {
        ...newProd,
        shelf_id: newProd.shelf_id || null,
        store_id: newProd.store_id || null,
      });
      setShowAdd(false);
      setNewProd({
        sku: '', barcode: '', name: '', brand: '', category: 'Biscuits',
        description: '', price: 0, unit: 'pack', min_stock_threshold: 10,
        initial_quantity: 20, store_id: stores[0]?.id || 0, shelf_id: 0,
      });
      loadData();
    } catch (err: any) {
      setError(err.message);
    }
  };

  const openEdit = (item: InventoryItem) => {
    setEditItem(item);
    setEditForm({
      barcode: item.barcode || '',
      name: item.product_name,
      brand: item.brand || '',
      category: item.category,
      price: item.price,
      unit: item.unit || 'unit',
      min_stock_threshold: item.min_stock_threshold,
    });
  };

  const handleEditProduct = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!editItem) return;
    setError('');
    try {
      await api.put(`/api/products/${editItem.product_id}`, editForm);
      setEditItem(null);
      loadData();
    } catch (err: any) {
      setError(err.message);
    }
  };

  const handleAdjust = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!adjustItem) return;
    try {
      await api.post(`/api/inventory/${adjustItem.id}/adjust`, {
        quantity_change: Number(qtyChange),
        transaction_type: txnType,
        notes: adjustNotes,
        update_visible_qty: visibleOverride !== '' ? Number(visibleOverride) : null,
      });
      setAdjustItem(null);
      setQtyChange(0);
      setVisibleOverride('');
      setAdjustNotes('');
      loadData();
    } catch (err: any) {
      setError(err.message);
    }
  };

  const handleDeleteProduct = async (productId: number) => {
    if (!confirm('Remove this product from the active catalog?')) return;
    try {
      await api.del(`/api/products/${productId}`);
      loadData();
    } catch (err: any) {
      setError(err.message);
    }
  };

  return (
    <div>
      <PageHeader
        title={t('page.inventory.title')}
        subtitle="Track verified warehouse stock separately from visually estimated shelf quantities."
        actions={
          user?.role === 'admin' && (
            <Button onClick={() => setShowAdd(true)}>
              <Plus className="w-4 h-4" /> Add Product
            </Button>
          )
        }
      />

      {error && <Notice variant="error" className="mb-4">{error}</Notice>}

      <Card className="mb-5 p-4">
        <div className="flex flex-wrap gap-3 items-center">
          <div className="relative flex-1 min-w-[220px]">
            <Search className="w-4 h-4 text-slate-400 absolute left-3 top-2.5" />
            <input
              type="text"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              onKeyDown={(e) => e.key === 'Enter' && loadData()}
              placeholder="Search by product name, SKU, or brand..."
              className="w-full pl-9 pr-3 py-2 text-sm border border-slate-300 rounded-lg focus:ring-2 focus:ring-teal-500"
            />
          </div>
          <select value={category} onChange={(e) => setCategory(e.target.value)} className="px-3 py-2 text-sm border border-slate-300 rounded-lg">
            <option value="all">All Categories</option>
            {categories.map((c) => <option key={c} value={c}>{c}</option>)}
          </select>
          <select value={statusFilter} onChange={(e) => setStatusFilter(e.target.value)} className="px-3 py-2 text-sm border border-slate-300 rounded-lg">
            <option value="all">All Statuses</option>
            <option value="In Stock">In Stock</option>
            <option value="Low Stock">Low Stock</option>
            <option value="Out of Stock">Out of Stock</option>
          </select>
          <Button variant="secondary" onClick={loadData}>Search</Button>
        </div>
      </Card>

      <Card>
        {loading ? (
          <LoadingSpinner />
        ) : items.length === 0 ? (
          <EmptyState icon={<Search className="w-6 h-6" />} title="No inventory items found" description="Try adjusting your search or add a new product." />
        ) : (
          <>
            <div className="overflow-x-auto">
              <table className="w-full text-xs text-left">
                <thead className="bg-slate-50 text-slate-600 border-b border-slate-200">
                  <tr>
                    <th className="px-4 py-3 cursor-pointer hover:text-slate-900" onClick={() => toggleSort('product_name')}>
                      <span className="inline-flex items-center gap-1">Product <ArrowUpDown className="w-3 h-3" /></span>
                    </th>
                    <th className="px-4 py-3">SKU</th>
                    <th className="px-4 py-3">Category / Brand</th>
                    <th className="px-4 py-3">Shelf</th>
                    <th className="px-4 py-3 text-right cursor-pointer hover:text-slate-900" onClick={() => toggleSort('registered_quantity')}>
                      <span className="inline-flex items-center gap-1">Registered Qty <ArrowUpDown className="w-3 h-3" /></span>
                    </th>
                    <th className="px-4 py-3 text-right cursor-pointer hover:text-slate-900" onClick={() => toggleSort('estimated_visible_quantity')}>
                      <span className="inline-flex items-center gap-1">Visible Est. <ArrowUpDown className="w-3 h-3" /></span>
                    </th>
                    <th className="px-4 py-3 text-right">Min Thr.</th>
                    <th className="px-4 py-3 text-right cursor-pointer hover:text-slate-900" onClick={() => toggleSort('price')}>
                      <span className="inline-flex items-center gap-1">Price <ArrowUpDown className="w-3 h-3" /></span>
                    </th>
                    <th className="px-4 py-3">Status</th>
                    <th className="px-4 py-3 text-right">Actions</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {pagedItems.map((item) => (
                    <tr key={item.id} className="hover:bg-slate-50/70">
                      <td className="px-4 py-3 font-semibold text-slate-900">{item.product_name}</td>
                      <td className="px-4 py-3 font-mono text-[11px] text-slate-600">{item.sku}</td>
                      <td className="px-4 py-3 text-slate-600">{item.category} &bull; {item.brand || '—'}</td>
                      <td className="px-4 py-3 text-slate-600">{item.shelf_code}</td>
                      <td className="px-4 py-3 text-right font-semibold text-slate-800">{item.registered_quantity}</td>
                      <td className="px-4 py-3 text-right font-semibold text-teal-700">~{item.estimated_visible_quantity}</td>
                      <td className="px-4 py-3 text-right text-slate-500">{item.min_stock_threshold}</td>
                      <td className="px-4 py-3 text-right">₹{item.price.toFixed(2)}</td>
                      <td className="px-4 py-3"><Badge variant={conditionVariant(item.availability_status)}>{item.availability_status}</Badge></td>
                      <td className="px-4 py-3 text-right space-x-1 whitespace-nowrap">
                        <Button size="sm" variant="secondary" onClick={() => { setAdjustItem(item); setVisibleOverride(String(item.estimated_visible_quantity)); }}>
                          <SlidersHorizontal className="w-3.5 h-3.5" /> Adjust
                        </Button>
                        {user?.role === 'admin' && (
                          <>
                            <Button size="sm" variant="ghost" onClick={() => openEdit(item)} title="Edit product">
                              <Edit3 className="w-3.5 h-3.5 text-slate-600" />
                            </Button>
                            <Button size="sm" variant="ghost" onClick={() => handleDeleteProduct(item.product_id)} title="Remove product">
                              <Trash2 className="w-3.5 h-3.5 text-rose-500" />
                            </Button>
                          </>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <div className="px-4 py-3 border-t border-slate-100 flex items-center justify-between text-xs text-slate-500">
              <span>Showing {(page - 1) * PAGE_SIZE + 1}–{Math.min(page * PAGE_SIZE, sortedItems.length)} of {sortedItems.length}</span>
              <div className="flex gap-2">
                <Button size="sm" variant="secondary" disabled={page <= 1} onClick={() => setPage(page - 1)}>Previous</Button>
                <span className="px-2 py-1.5 font-medium text-slate-700">Page {page} / {totalPages}</span>
                <Button size="sm" variant="secondary" disabled={page >= totalPages} onClick={() => setPage(page + 1)}>Next</Button>
              </div>
            </div>
          </>
        )}
      </Card>

      {/* Add Product Modal */}
      <Modal open={showAdd} onClose={() => setShowAdd(false)} title="Add New Retail Product">
        <form onSubmit={handleAddProduct} className="space-y-3">
          <div className="grid grid-cols-2 gap-3">
            <div><label className="block text-xs font-medium text-slate-700 mb-1">SKU *</label><input required value={newProd.sku} onChange={(e) => setNewProd({ ...newProd, sku: e.target.value })} className="w-full px-3 py-2 text-sm border border-slate-300 rounded-lg" /></div>
            <div><label className="block text-xs font-medium text-slate-700 mb-1">Barcode</label><input value={newProd.barcode} onChange={(e) => setNewProd({ ...newProd, barcode: e.target.value })} className="w-full px-3 py-2 text-sm border border-slate-300 rounded-lg" /></div>
          </div>
          <div><label className="block text-xs font-medium text-slate-700 mb-1">Product Name *</label><input required value={newProd.name} onChange={(e) => setNewProd({ ...newProd, name: e.target.value })} className="w-full px-3 py-2 text-sm border border-slate-300 rounded-lg" /></div>
          <div className="grid grid-cols-2 gap-3">
            <div><label className="block text-xs font-medium text-slate-700 mb-1">Brand</label><input value={newProd.brand} onChange={(e) => setNewProd({ ...newProd, brand: e.target.value })} className="w-full px-3 py-2 text-sm border border-slate-300 rounded-lg" /></div>
            <div><label className="block text-xs font-medium text-slate-700 mb-1">Category *</label><input required value={newProd.category} onChange={(e) => setNewProd({ ...newProd, category: e.target.value })} className="w-full px-3 py-2 text-sm border border-slate-300 rounded-lg" /></div>
          </div>
          <div className="grid grid-cols-3 gap-3">
            <div><label className="block text-xs font-medium text-slate-700 mb-1">Price (₹)</label><input type="number" step="0.01" required value={newProd.price} onChange={(e) => setNewProd({ ...newProd, price: Number(e.target.value) })} className="w-full px-3 py-2 text-sm border border-slate-300 rounded-lg" /></div>
            <div><label className="block text-xs font-medium text-slate-700 mb-1">Initial Qty</label><input type="number" required value={newProd.initial_quantity} onChange={(e) => setNewProd({ ...newProd, initial_quantity: Number(e.target.value) })} className="w-full px-3 py-2 text-sm border border-slate-300 rounded-lg" /></div>
            <div><label className="block text-xs font-medium text-slate-700 mb-1">Min Threshold</label><input type="number" required value={newProd.min_stock_threshold} onChange={(e) => setNewProd({ ...newProd, min_stock_threshold: Number(e.target.value) })} className="w-full px-3 py-2 text-sm border border-slate-300 rounded-lg" /></div>
          </div>
          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="block text-xs font-medium text-slate-700 mb-1">Store</label>
              <select value={newProd.store_id} onChange={(e) => setNewProd({ ...newProd, store_id: Number(e.target.value), shelf_id: 0 })} className="w-full px-3 py-2 text-sm border border-slate-300 rounded-lg">
                {stores.map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}
              </select>
            </div>
            <div>
              <label className="block text-xs font-medium text-slate-700 mb-1">Shelf</label>
              <select value={newProd.shelf_id} onChange={(e) => setNewProd({ ...newProd, shelf_id: Number(e.target.value) })} className="w-full px-3 py-2 text-sm border border-slate-300 rounded-lg">
                <option value={0}>Unassigned</option>
                {shelves.filter((s) => s.store_id === newProd.store_id).map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}
              </select>
            </div>
          </div>
          <div className="flex justify-end gap-2 pt-2">
            <Button type="button" variant="secondary" onClick={() => setShowAdd(false)}>Cancel</Button>
            <Button type="submit">Save Product</Button>
          </div>
        </form>
      </Modal>

      {/* Edit Product Modal */}
      <Modal open={!!editItem} onClose={() => setEditItem(null)} title={`Edit Product — ${editItem?.sku}`}>
        <form onSubmit={handleEditProduct} className="space-y-3">
          <div><label className="block text-xs font-medium text-slate-700 mb-1">Product Name *</label><input required value={editForm.name} onChange={(e) => setEditForm({ ...editForm, name: e.target.value })} className="w-full px-3 py-2 text-sm border border-slate-300 rounded-lg" /></div>
          <div className="grid grid-cols-2 gap-3">
            <div><label className="block text-xs font-medium text-slate-700 mb-1">Brand</label><input value={editForm.brand} onChange={(e) => setEditForm({ ...editForm, brand: e.target.value })} className="w-full px-3 py-2 text-sm border border-slate-300 rounded-lg" /></div>
            <div><label className="block text-xs font-medium text-slate-700 mb-1">Category *</label><input required value={editForm.category} onChange={(e) => setEditForm({ ...editForm, category: e.target.value })} className="w-full px-3 py-2 text-sm border border-slate-300 rounded-lg" /></div>
          </div>
          <div className="grid grid-cols-3 gap-3">
            <div><label className="block text-xs font-medium text-slate-700 mb-1">Price (₹)</label><input type="number" step="0.01" required value={editForm.price} onChange={(e) => setEditForm({ ...editForm, price: Number(e.target.value) })} className="w-full px-3 py-2 text-sm border border-slate-300 rounded-lg" /></div>
            <div><label className="block text-xs font-medium text-slate-700 mb-1">Min Threshold</label><input type="number" required value={editForm.min_stock_threshold} onChange={(e) => setEditForm({ ...editForm, min_stock_threshold: Number(e.target.value) })} className="w-full px-3 py-2 text-sm border border-slate-300 rounded-lg" /></div>
            <div><label className="block text-xs font-medium text-slate-700 mb-1">Barcode</label><input value={editForm.barcode} onChange={(e) => setEditForm({ ...editForm, barcode: e.target.value })} className="w-full px-3 py-2 text-sm border border-slate-300 rounded-lg" /></div>
          </div>
          <div className="flex justify-end gap-2 pt-2">
            <Button type="button" variant="secondary" onClick={() => setEditItem(null)}>Cancel</Button>
            <Button type="submit">Update Product</Button>
          </div>
        </form>
      </Modal>

      {/* Adjust Stock Modal */}
      <Modal open={!!adjustItem} onClose={() => setAdjustItem(null)} title={`Adjust Stock — ${adjustItem?.product_name}`}>
        {adjustItem && (
          <form onSubmit={handleAdjust} className="space-y-4">
            <div className="text-xs bg-slate-50 p-3 rounded-lg flex justify-between">
              <span>Current Warehouse: <strong>{adjustItem.registered_quantity}</strong></span>
              <span>Current Visible Est.: <strong>~{adjustItem.estimated_visible_quantity}</strong></span>
            </div>
            <div>
              <label className="block text-xs font-medium text-slate-700 mb-1">Transaction Type</label>
              <select value={txnType} onChange={(e) => setTxnType(e.target.value)} className="w-full px-3 py-2 text-sm border border-slate-300 rounded-lg">
                <option value="restock">Restock (+)</option>
                <option value="sale">Sale Outflow (-)</option>
                <option value="adjustment">Manual Adjustment (+/-)</option>
                <option value="audit">Stock Audit</option>
                <option value="damage">Damaged Write-Off (-)</option>
              </select>
            </div>
            <div className="grid grid-cols-2 gap-3">
              <div><label className="block text-xs font-medium text-slate-700 mb-1">Quantity Change</label><input type="number" required value={qtyChange} onChange={(e) => setQtyChange(Number(e.target.value))} className="w-full px-3 py-2 text-sm border border-slate-300 rounded-lg" /></div>
              <div><label className="block text-xs font-medium text-slate-700 mb-1">Update Visible Shelf Qty</label><input type="number" min={0} value={visibleOverride} onChange={(e) => setVisibleOverride(e.target.value)} className="w-full px-3 py-2 text-sm border border-slate-300 rounded-lg" /></div>
            </div>
            <div><label className="block text-xs font-medium text-slate-700 mb-1">Notes</label><textarea rows={2} value={adjustNotes} onChange={(e) => setAdjustNotes(e.target.value)} className="w-full px-3 py-2 text-sm border border-slate-300 rounded-lg" placeholder="Optional verification notes..." /></div>
            <div className="flex justify-end gap-2">
              <Button type="button" variant="secondary" onClick={() => setAdjustItem(null)}>Cancel</Button>
              <Button type="submit">Apply Adjustment</Button>
            </div>
          </form>
        )}
      </Modal>
    </div>
  );
};
