const { onSchedule } = require('firebase-functions/v2/scheduler');
const { initializeApp } = require('firebase-admin/app');
const { getMessaging } = require('firebase-admin/messaging');
const { getFirestore } = require('firebase-admin/firestore');
initializeApp();
exports.weeklyDrawNotice = onSchedule({schedule:'30 23 * * 6',timeZone:'Asia/Seoul',region:'asia-northeast3'}, async()=>{
 const db=getFirestore(), snap=await db.collection('pushTokens').get();
 const tokens=snap.docs.map(d=>d.get('token')).filter(Boolean);
 for(let i=0;i<tokens.length;i+=500){const batch=tokens.slice(i,i+500);const result=await getMessaging().sendEachForMulticast({tokens:batch,notification:{title:'끼끼의 픽 데이터 확인',body:'이번 주 최신 회차 결과를 확인해 보세요.'},data:{type:'draw-update'}});const dead=[];result.responses.forEach((r,j)=>{if(!r.success && ['messaging/registration-token-not-registered','messaging/invalid-registration-token'].includes(r.error?.code))dead.push(batch[j]);});if(dead.length){for(let k=0;k<dead.length;k+=30){const q=await db.collection('pushTokens').where('token','in',dead.slice(k,k+30)).get();for(const d of q.docs)await d.ref.delete();}}}
});
