const {test}=require('node:test');const assert=require('node:assert/strict');const {fiscalMedian,fiscalAlerts}=require('../dist/fiscal-alerts.js');
const city=(i,n,p=1000,group='A')=>({code:String(i),name:'試験市',years:{2024:{official:{},population:p,group,spending:{'議会費':n}}}});
test('median handles even and odd samples',()=>{assert.equal(fiscalMedian([9,1,3]),3);assert.equal(fiscalMedian([1,3]),2)});
test('leave-one-out peer median and ratio',()=>{const a=Array.from({length:11},(_,i)=>city(i,i===0?300:100));const r=fiscalAlerts(a);assert.equal(r.length,1);assert.equal(r[0].ratio,3);assert.equal(r[0].peerCount,10)});
test('small groups, zero median and missing data do not flag',()=>{assert.equal(fiscalAlerts(Array.from({length:10},(_,i)=>city(i,i===0?300:100))).length,0);assert.equal(fiscalAlerts(Array.from({length:11},(_,i)=>city(i,i===0?300:0))).length,0);assert.equal(fiscalAlerts([city(1,300,0)]).length,0)});
