import { useEffect, useState } from 'react';
import axios from 'axios';
import { Tag, RefreshCw } from 'lucide-react';

interface MarkdownRec {
  sku_id: string;
  sku_name: string;
  category: string;
  current_stock: number;
  original_price: number;
  discount_percentage: number;
  discounted_price: number;
  expected_units_sold: number;
  expected_revenue: number;
  expected_profit: number;
}

export const MarkdownOptimization: React.FC = () => {
  const [recommendations, setRecommendations] = useState<MarkdownRec[]>([]);
  const [isLoading, setIsLoading] = useState(true);

  useEffect(() => {
    const fetchMarkdownRecs = async () => {
      try {
        const res = await axios.get('http://localhost:8000/recommendations/markdowns');
        setRecommendations(res.data);
      } catch (error) {
        console.error('Error fetching markdown recommendations:', error);
      } finally {
        setIsLoading(false);
      }
    };
    fetchMarkdownRecs();
  }, []);

  if (isLoading) {
    return (
      <div className="flex h-full items-center justify-center">
        <RefreshCw className="h-8 w-8 text-indigo-400 animate-spin" />
      </div>
    );
  }

  // Calculate sum metrics
  const totalItems = recommendations.length;
  const totalExpectedRevenue = recommendations.reduce((sum, r) => sum + r.expected_revenue, 0);
  const totalExpectedProfit = recommendations.reduce((sum, r) => sum + r.expected_profit, 0);

  return (
    <div className="space-y-6 animate-fadeIn">
      {/* Description Summary Card */}
      <div className="glass-panel p-6 rounded-2xl flex flex-col md:flex-row justify-between items-start md:items-center gap-6">
        <div className="space-y-1">
          <h2 className="text-base font-bold text-slate-200">AI Markdown Optimization Suggestions</h2>
          <p className="text-xs text-slate-400 max-w-xl leading-relaxed">
            The optimization engine simulates multiple discount schedules (5% to 25%) using historical sales elasticities. 
            It identifies markdown rates that clear excess stock while maximizing gross profit margins.
          </p>
        </div>

        <div className="flex gap-6">
          <div className="bg-slate-800/40 p-4 rounded-xl text-center min-w-[100px]">
            <p className="text-[10px] text-slate-500 font-bold uppercase">Overstocked SKUs</p>
            <p className="text-lg font-bold text-slate-200 mt-1">{totalItems}</p>
          </div>
          <div className="bg-indigo-500/10 p-4 rounded-xl text-center min-w-[120px] border border-indigo-500/20">
            <p className="text-[10px] text-indigo-400 font-bold uppercase">Est. Revenue</p>
            <p className="text-lg font-bold text-indigo-300 mt-1">${totalExpectedRevenue.toLocaleString(undefined, {minimumFractionDigits: 2, maximumFractionDigits: 2})}</p>
          </div>
          <div className="bg-emerald-500/10 p-4 rounded-xl text-center min-w-[120px] border border-emerald-500/20">
            <p className="text-[10px] text-emerald-400 font-bold uppercase">Est. Profit</p>
            <p className="text-lg font-bold text-emerald-300 mt-1">${totalExpectedProfit.toLocaleString(undefined, {minimumFractionDigits: 2, maximumFractionDigits: 2})}</p>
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
                  <th className="px-6 py-4 text-center">Stock</th>
                  <th className="px-6 py-4 text-right">Orig. Price</th>
                  <th className="px-6 py-4 text-center">Discount</th>
                  <th className="px-6 py-4 text-right">Sale Price</th>
                  <th className="px-6 py-4 text-center">Proj. Sales</th>
                  <th className="px-6 py-4 text-right">Proj. Profit</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/40 text-xs">
                {recommendations.map((rec) => (
                  <tr key={rec.sku_id} className="hover:bg-slate-800/10 transition-colors">
                    <td className="px-6 py-4 font-semibold text-indigo-400">{rec.sku_id}</td>
                    <td className="px-6 py-4 text-slate-200 font-medium max-w-[200px] truncate">{rec.sku_name}</td>
                    <td className="px-6 py-4 text-slate-400 uppercase font-medium text-[10px]">{rec.category}</td>
                    <td className="px-6 py-4 text-center font-semibold text-slate-300">{rec.current_stock}</td>
                    <td className="px-6 py-4 text-right text-slate-400 font-medium">${rec.original_price}</td>
                    <td className="px-6 py-4 text-center">
                      <span className="bg-yellow-500/10 text-yellow-400 border border-yellow-500/20 px-2 py-0.5 rounded-full font-bold">
                        {(rec.discount_percentage * 100).toFixed(0)}%
                      </span>
                    </td>
                    <td className="px-6 py-4 text-right font-semibold text-indigo-300">${rec.discounted_price}</td>
                    <td className="px-6 py-4 text-center font-medium text-slate-300">{rec.expected_units_sold} units</td>
                    <td className="px-6 py-4 text-right font-bold text-emerald-400">${rec.expected_profit.toLocaleString()}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          <div className="p-12 text-center text-xs text-slate-500 space-y-2">
            <Tag className="h-8 w-8 text-slate-600 mx-auto" />
            <p>No active overstock products found.</p>
            <p className="text-[10px] text-slate-600">Ensure the ML engine is refreshed to classify items.</p>
          </div>
        )}
      </div>
    </div>
  );
};
