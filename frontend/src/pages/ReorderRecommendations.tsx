import { useEffect, useState } from 'react';
import axios from 'axios';
import { ShoppingCart, RefreshCw } from 'lucide-react';

interface ReorderRec {
  sku_id: string;
  sku_name: string;
  category: string;
  current_stock: number;
  recommended_quantity: number;
  expected_stockout_date: string;
  risk_level: string;
  stockout_probability: number;
}

export const ReorderRecommendations: React.FC = () => {
  const [recommendations, setRecommendations] = useState<ReorderRec[]>([]);
  const [isLoading, setIsLoading] = useState(true);

  useEffect(() => {
    const fetchReorderRecs = async () => {
      try {
        const res = await axios.get('http://localhost:8000/recommendations/reorders');
        setRecommendations(res.data);
      } catch (error) {
        console.error('Error fetching reorder recommendations:', error);
      } finally {
        setIsLoading(false);
      }
    };
    fetchReorderRecs();
  }, []);

  if (isLoading) {
    return (
      <div className="flex h-full items-center justify-center">
        <RefreshCw className="h-8 w-8 text-indigo-400 animate-spin" />
      </div>
    );
  }

  const totalOrders = recommendations.length;
  const totalReorderVolume = recommendations.reduce((sum, r) => sum + r.recommended_quantity, 0);
  const criticalOrders = recommendations.filter(r => r.risk_level === 'HIGH').length;

  return (
    <div className="space-y-6 animate-fadeIn">
      {/* Overview Cards */}
      <div className="glass-panel p-6 rounded-2xl flex flex-col md:flex-row justify-between items-start md:items-center gap-6">
        <div className="space-y-1">
          <h2 className="text-base font-bold text-slate-200">AI Reorder Replenishment Suggestions</h2>
          <p className="text-xs text-slate-400 max-w-xl leading-relaxed">
            These inventory recommendations target SKUs in `UNDERSTOCK` or `STOCKOUT RISK` health states. 
            Reorder quantities are calculated to cover predicted 30-day demand plus safety buffers, accounting for category lead times.
          </p>
        </div>

        <div className="flex gap-6">
          <div className="bg-slate-800/40 p-4 rounded-xl text-center min-w-[100px]">
            <p className="text-[10px] text-slate-500 font-bold uppercase">SKUs to Reorder</p>
            <p className="text-lg font-bold text-slate-200 mt-1">{totalOrders}</p>
          </div>
          <div className="bg-pink-500/10 p-4 rounded-xl text-center min-w-[100px] border border-pink-500/20">
            <p className="text-[10px] text-pink-400 font-bold uppercase">Critical Risks</p>
            <p className="text-lg font-bold text-pink-300 mt-1">{criticalOrders}</p>
          </div>
          <div className="bg-indigo-500/10 p-4 rounded-xl text-center min-w-[120px] border border-indigo-500/20">
            <p className="text-[10px] text-indigo-400 font-bold uppercase">Order volume</p>
            <p className="text-lg font-bold text-indigo-300 mt-1">{totalReorderVolume.toLocaleString()} units</p>
          </div>
        </div>
      </div>

      {/* Main Recommendations Table */}
      <div className="glass-panel rounded-2xl overflow-hidden">
        {recommendations.length > 0 ? (
          <div className="overflow-x-auto">
            <table className="w-full text-left border-collapse">
              <thead>
                <tr className="border-b border-slate-800/80 bg-slate-800/20 text-[10px] text-slate-400 font-bold uppercase tracking-wider">
                  <th className="px-6 py-4">SKU Code</th>
                  <th className="px-6 py-4">Product Name</th>
                  <th className="px-6 py-4">Category</th>
                  <th className="px-6 py-4 text-center">On-Hand Stock</th>
                  <th className="px-6 py-4 text-center">Risk Level</th>
                  <th className="px-6 py-4 text-center">Stockout Prob.</th>
                  <th className="px-6 py-4 text-center">Expected Stockout</th>
                  <th className="px-6 py-4 text-right">Reorder Qty</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/40 text-xs">
                {recommendations.map((rec) => (
                  <tr key={rec.sku_id} className="hover:bg-slate-800/10 transition-colors">
                    <td className="px-6 py-4 font-semibold text-indigo-400">{rec.sku_id}</td>
                    <td className="px-6 py-4 text-slate-200 font-medium max-w-[200px] truncate">{rec.sku_name}</td>
                    <td className="px-6 py-4 text-slate-400 uppercase font-medium text-[10px]">{rec.category}</td>
                    <td className="px-6 py-4 text-center font-semibold text-slate-300">{rec.current_stock}</td>
                    <td className="px-6 py-4 text-center">
                      <span className={`px-2 py-0.5 rounded text-[10px] font-bold ${
                        rec.risk_level === 'HIGH' ? 'text-pink-400 bg-pink-500/10' :
                        rec.risk_level === 'MEDIUM' ? 'text-yellow-400 bg-yellow-500/10' :
                        'text-emerald-400 bg-emerald-500/10'
                      }`}>
                        {rec.risk_level}
                      </span>
                    </td>
                    <td className="px-6 py-4 text-center font-semibold text-slate-400">
                      {(rec.stockout_probability * 100).toFixed(0)}%
                    </td>
                    <td className="px-6 py-4 text-center font-medium text-slate-300">
                      {rec.expected_stockout_date ? rec.expected_stockout_date : 'Immediate'}
                    </td>
                    <td className="px-6 py-4 text-right font-bold text-indigo-300">
                      {rec.recommended_quantity} units
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          <div className="p-12 text-center text-xs text-slate-500 space-y-2">
            <ShoppingCart className="h-8 w-8 text-slate-600 mx-auto" />
            <p>No replenishment recommendations currently needed.</p>
            <p className="text-[10px] text-slate-600">Inventory levels are healthy across the monitored database.</p>
          </div>
        )}
      </div>
    </div>
  );
};
