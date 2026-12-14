import assert from 'node:assert/strict'
import {engineering} from './engineering.ts'
for (const [x,u,expected] of [[.9999999,'m','1 m'],[999.9999e-6,'m','1 mm'],[-.9999999,'m','-1 m'],[-0,'m','0 m'],[1e-16,'m','1e-16 m'],[-1e-30,'m','-1e-30 m'],[1e-12,'m²','1 µm²'],[Number.MAX_VALUE,'m','1.79769e+308 m'],[.01,'Pa s','10 mPa·s'],[123e-12,'m³','123 nL'],[NaN,'m','Unavailable']]) {assert.equal(engineering(x,u),expected);console.log(x,u,expected)}
