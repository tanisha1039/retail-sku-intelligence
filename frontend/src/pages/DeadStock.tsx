import { useEffect, useState } from 'react';
import axios from 'axios';
import { RefreshCw, Archive } from 'lucide-react';

interface DeadStockRec {
  sku_id: string;
  sku_name: string;
  category: string;
  current_stock: number;
  days_since_last_sale: number;
  inventory_value: number;
}

export const DeadStock: React.FC = () => {
  const [deadStockList, setDeadStockList] = useState<DeadStockRec[]>([]);
  const [isLoading, setIsLoading] = useState(true);

  useEffect(() => {
    const fetchDeadStock = async () => {
      try {
        const res = await axios.get('http://localhost:8000/recommendations/dead-stock');
        setDeadStockList(res.data);
      } catch (error) {
        console.error('Error fetching dead stock:', error);
      } finally {
        setIsLoading(false);
      }
    };
    fetchDeadStock();
  }, []);

  if (isLoading) {
    return (
      <div className="flex h-full items-center justify-center">
        <RefreshCw className="h-8 w-8 text-indigo-400 animate-spin" />
      </div>
    );
  }

  const totalSKUs = deadStockList.length;
  const totalValue = deadStockList.reduce((sum, r) => sum + r.inventory_value, 0);
  const totalUnits = deadStockList.reduce((sum, r) => sum + r.current_stock, 0);

  return (
    <div className="space-y-6 animate-fadeIn">
      {/* Overview Card */}
      <div className="glass-panel p-6 rounded-2xl flex flex-col md:flex-row justify-between items-start md:items-center gap-6">
        <div className="space-y-1">
          <h2 className="text-base font-bold text-slate-200">Dead Stock Clearance Catalog</h2>
          <p className="text-xs text-slate-400 max-w-xl leading-relaxed">
            Dead stock is defined as items holding physical inventory that have recorded **zero sales transactions in the last 60 days**. 
            These lock up capital and occupy valuable shelf space, indicating clearance action is required.
          </p>
        </div>

        <div className="flex gap-6">
          <div className="bg-slate-800/40 p-4 rounded-xl text-center min-w-[100px]">
            <p className="text-[10px] text-slate-500 font-bold uppercase">Dead SKUs</p>
            <p className="text-lg font-bold text-slate-200 mt-1">{totalSKUs}</p>
          </div>
          <div className="bg-slate-800/40 p-4 rounded-xl text-center min-w-[100px]">
            <p className="text-[10px] text-slate-500 font-bold uppercase">Total Units</p>
            <p className="text-lg font-bold text-slate-200 mt-1">{totalUnits.toLocaleString()}</p>
          </div>
          <div className="bg-red-500/10 p-4 rounded-xl text-center min-w-[140px] border border-red-500/20">
            <p className="text-[10px] text-red-400 font-bold uppercase">Frozen Value</p>
            <p className="text-lg font-bold text-red-300 mt-1">${totalValue.toLocaleString(undefined, {minimumFractionDigits: 2, maximumFractionDigits: 2})}</p>
          </div>
        </div>
      </div>

      {/* Main Table */}
      <div className="glass-panel rounded-2xl overflow-hidden">
        {deadStockList.length > 0 ? (
          <div className="overflow-x-auto">
            <table className="w-full text-left border-collapse">
              <thead>
                <tr className="border-b border-slate-800/80 bg-slate-800/20 text-[10px] text-slate-400 font-bold uppercase tracking-wider">
                  <th className="px-6 py-4">SKU Code</th>
                  <th className="px-6 py-4">Product Name</th>
                  <th className="px-6 py-4">Category</th>
                  <th className="px-6 py-4 text-center">Current Stock</th>
                  <th className="px-6 py-4 text-center">Days Idle</th>
                  <th className="px-6 py-4 text-right">Carrying Capital</th>
                  <th className="px-6 py-4 text-center">Clearance Action</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/40 text-xs">
                {deadStockList.map((rec) => (
                  <tr key={rec.sku_id} className="hover:bg-slate-800/10 transition-colors">
                    <td className="px-6 py-4 font-semibold text-indigo-400">{rec.sku_id}</td>
                    <td className="px-6 py-4 text-slate-200 font-medium max-w-[200px] truncate">{rec.sku_name}</td>
                    <td className="px-6 py-4 text-slate-400 uppercase font-medium text-[10px]">{rec.category}</td>
                    <td className="px-6 py-4 text-center font-semibold text-slate-300">{rec.current_stock} units</td>
                    <td className="px-6 py-4 text-center font-semibold text-red-400">
                      {rec.days_since_last_sale} days
                    </td>
                    <td className="px-6 py-4 text-right font-bold text-slate-300">
                      ${rec.inventory_value.toLocaleString(undefined, {minimumFractionDigits: 2, maximumFractionDigits: 2})}
                    </td>
                    <td className="px-6 py-4 text-center">
                      <span className="bg-red-500/10 text-red-400 border border-red-500/20 px-2.5 py-1 rounded text-[10px] font-bold">
                        Clearance Campaign
                      </span>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          <div className="p-12 text-center text-xs text-slate-500 space-y-2">
            <Archive className="h-8 w-8 text-slate-600 mx-auto" />
            <p>No dead stock detected.</p>
            <p className="text-[10px] text-slate-600">All products have recorded sales activity within the last 60 days.</p>
          </div>
        )}
      </div>
    </div>
  );
};
