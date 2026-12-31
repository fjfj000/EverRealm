// TASK-04：只模拟游戏数值。每个进程处理一个参数格；父进程提供从现行源表抽出的面板。
#include <algorithm>
#include <array>
#include <cassert>
#include <cmath>
#include <cstdint>
#include <iomanip>
#include <iostream>
#include <numeric>
#include <string>
#include <vector>
using namespace std;
constexpr int N=16, G=8, R=4, S=4, T=600;
using Counts=array<array<int,S>,R>;
struct Rng {
    uint64_t state;
    uint64_t next() {
        uint64_t z=(state+=UINT64_C(0x9e3779b97f4a7c15));
        z=(z^(z>>30))*UINT64_C(0xbf58476d1ce4e5b9);
        z=(z^(z>>27))*UINT64_C(0x94d049bb133111eb);
        return z^(z>>31);
    }
    double uniform(){return ((next()>>12)+0.5)*0x1p-52;}
    // 二项分布的逆 CDF；分块避免 (1-p)^n 下溢，互补对高命中率加速。
    int bin(int n,double p) {
        if(!n||p<=0)return 0;
        if(p>=1)return n;
        if(p>0.5)return n-bin(n,1-p);
        int step=p*n>18 ? int(18/p) : n, total=0;
        while(n){
            int m=min(n,step), k=0;
            double q=exp(m*log1p(-p)), x=uniform(), odds=p/(1-p);
            while(x>q&&k<m){x-=q;q*=double(m-k)/(k+1)*odds;++k;}
            total+=k;n-=m;
        }
        return total;
    }
};
struct Unit {double atk,hp,ammo,cap,taken,surv,food,gold,faith,steel,oil;int cycle,immune;};
struct Rank {double atk,hp,surv,up;};
struct Group {
    int id, initial, rear[R]{}, nr=1, alive=0;
    Counts n{};
    double damage=0;
};
struct Side {
    int ng=0, off=0, healthy=0, initial=0, fill=0;
    double ammo=0, fort=0, trench=0, trenchInitial=0;
    Group g[G]{};
};
struct Config {
    int trials, cap, ticks, fatigueSide, aux, inf, mg, aa, machine, monk, artillery, fixed;
    uint64_t seed;
    double ammoMult, dailyMult, terrainDef, secondsDay, ticksSec, fatigueDays, fatiguePenalty;
    double morale,hit,offFood,offGold,aura,infAtkBonus,knowledgeBase,victoryMult;
    Unit u[N]{}; Rank rank[R]{};
    double weight[N][N]{}, counter[N][N]{}, baseHit, hpRatio[S], injuryAtk[S];
    Side templateSide[2]{};
} c;
struct Stat {
    int wins[4]{},hist[T+1]{}, firstEnd=0, firstDefenseGone=0;
    double sumRounds=0;
    // 双方费用、战损、目标流量均为跨局总量；Python 导出时统一取均值。
    struct Ledger {
        double shots=0,hits=0,ammo=0,days=0,food=0,gold=0,faith=0,dead=0,inj=0,knowledge=0;
        double firstLost=0,trenchDmg=0,trenchRounds=0,fortDmg=0,fill=0,steel=0,oil=0,emergency=0;
        double unit[N][8]{}, alloc[N][N]{}, first[N][N]{}, dmg[N][N]{};
        double squared[6]{};
        array<double,6> moments()const{return {dead,inj,ammo,food,days,knowledge};}
    } side[2];
} stat;
int pop(const array<int,S>& ns){return accumulate(ns.begin(),ns.end(),0);}
void refresh(Side& a) {
    a.healthy=0;
    for(int j=0;j<a.ng;j++){
        auto& g=a.g[j];g.alive=0;
        for(int r=0;r<g.nr;r++){
            g.alive+=pop(g.n[r]);
            if(c.u[g.id].atk)a.healthy+=g.n[r][0]+g.rear[r];
        }
    }
}
void fillFront(Side& a) {
    // 容量用半点可精确表示。伤员留前线；所有预备队场景均为单兵种，无跨兵种抢位。
    double free=c.cap;
    for(int j=0;j<a.ng;j++)free-=a.g[j].alive*c.u[a.g[j].id].cap;
    assert(free>=0);
    for(int j=0;j<a.ng;j++){
        auto& g=a.g[j];double size=c.u[g.id].cap;
        for(int r=0;r<g.nr;r++){
            int n=min(g.rear[r],int(free/size));
            g.rear[r]-=n;g.n[r][0]+=n;free-=size*n;a.fill+=n;
        }
    }
    refresh(a);
}
struct Shares {int k=0,idx[G+1]{};double v[G+1]{};};
Shares getShares(const Side& tar,int id) {
    Shares s; double total=0;
    for(int j=0;j<tar.ng;j++)if(tar.g[j].alive){
        s.idx[s.k]=j;s.v[s.k]=c.weight[id][tar.g[j].id]*tar.g[j].alive;
        total+=s.v[s.k++];
    }
    if(tar.fort>0){s.idx[s.k]=tar.ng;s.v[s.k]=c.weight[id][c.fixed];total+=s.v[s.k++];}
    if(!total)for(int i=0;i<s.k;i++)total+=(s.v[i]=s.idx[i]==tar.ng?1:tar.g[s.idx[i]].alive);
    assert(total>0&&s.k>0);
    for(int i=0;i<s.k;i++)s.v[i]/=total;
    if(s.k>1){
        int top=max_element(s.v,s.v+s.k)-s.v;
        if(s.v[top]>0.85){
            // 溢出不丢失，按其余组权重重新分配；若其余均零按有效人数分摊。
            double other=0;
            for(int i=0;i<s.k;i++)if(i!=top)other+=s.v[i];
            if(other==0)for(int i=0;i<s.k;i++)if(i!=top)
                other+=(s.v[i]=s.idx[i]==tar.ng?1:tar.g[s.idx[i]].alive);
            for(int i=0;i<s.k;i++)if(i!=top)s.v[i]=0.15*s.v[i]/other;
            s.v[top]=0.85;
        }
    }
    return s;
}
array<int,G+1> split(const Shares& s,int budget) {
    array<int,G+1> out{};double frac[G+1];int left=budget;
    // 推荐最大余数法，若可行保持单组整数上限；预算 1 无法同时满足两侧份额。
    int cap=s.k==1||budget==1?budget:int(floor(budget*0.85));
    for(int i=0;i<s.k;i++){double x=s.v[i]*budget;out[i]=min(cap,int(x));frac[i]=x-out[i];left-=out[i];}
    while(left--){
        int best=-1;
        for(int i=0;i<s.k;i++)if(out[i]<cap&&(best<0||frac[i]>frac[best]))best=i;
        assert(best>=0);out[best]++;frac[best]--;
    }
    return out;
}
void fire(Side& src,Side& tar,int side,int round,Rng& rng,double days) {
    auto& l=stat.side[side];
    double hit=min(1., c.baseHit+(src.off?c.hit:0.));
    for(int j=0;j<=src.ng;j++){
        bool fort=j==src.ng;
        if(fort&&src.fort<=0)continue;
        int id=fort?c.fixed:src.g[j].id;
        const auto& u=c.u[id];
        if(!u.cycle||(round-1)%u.cycle||(!fort&&!src.g[j].alive))continue;
        Shares shares=getShares(tar,id);
        double morale=u.immune?1:1+(src.off?c.morale+c.aura:0)
                  +((side==c.fatigueSide&&(round-1)*days<c.fatigueDays)?c.fatiguePenalty:0);
        double atk=u.atk*morale*(src.off&&(id==c.inf||id==c.mg)?1+c.infAtkBonus:1);
        double price=u.ammo*c.ammoMult;
        for(int r=0;r<(fort?1:src.g[j].nr);r++)for(int s=0;s<(fort?1:3);s++){
            int budget=fort?1:src.g[j].n[r][s];
            if(price)budget=min(budget,int(src.ammo/price));
            if(!budget)continue;
            src.ammo-=budget*price;l.ammo+=budget*price;l.shots+=budget;
            auto alloc=split(shares,budget);
            for(int k=0;k<shares.k;k++)if(alloc[k]){
                int idx=shares.idx[k],tid=idx==tar.ng?c.fixed:tar.g[idx].id;
                int hits=rng.bin(alloc[k],hit);
                double dmg=hits*atk*c.rank[r].atk*c.injuryAtk[s]*c.counter[id][tid]*(side==0?c.terrainDef:1.);
                l.hits+=hits;l.alloc[id][tid]+=alloc[k];if(round==1)l.first[id][tid]+=alloc[k];
                // 只缓存事件；两方行动都计划完成之前，不改变任何目标生死或设施状态。
                if(idx==tar.ng)tar.g[G-1].damage+=dmg;
                else tar.g[idx].damage+=dmg;
                l.dmg[id][tid]+=dmg;
            }
        }
    }
}
void resolve(Side& a,int side,int round,Rng& casualty,Rng& injury,double days) {
    auto& l=stat.side[side];
    double redirected=0,raw=0;
    for(int j=0;j<a.ng;j++)raw+=a.g[j].damage;
    if(a.trench>0){
        l.trenchRounds++;
        // 击穿轮只拦截剩余耐久能负担的原伤；剩余原伤按各兵种受击占比回流士兵。
        redirected=min(raw*0.30,a.trench/0.60);a.trench=max(0.,a.trench-0.60*redirected);
        if(a.trench<1e-8)a.trench=0;
        l.trenchDmg+=0.60*redirected;
    }
    double fortDmg=min(a.fort,a.g[G-1].damage);
    a.fort-=fortDmg;l.fortDmg+=fortDmg;a.g[G-1].damage=0;
    if(a.off){l.food+=c.offFood*days*c.dailyMult;l.gold+=c.offGold*days*c.dailyMult;l.days+=days;}
    for(int j=0;j<a.ng;j++){
        auto& g=a.g[j];auto& u=c.u[g.id];
        double effective=g.damage*(raw?1-redirected/raw:1)*u.taken;
        l.unit[g.id][6]+=effective;g.damage=0;
        double pressure=g.alive?effective/g.alive:0;
        for(int r=0;r<g.nr;r++){
            int alive=pop(g.n[r])+g.rear[r];l.days+=days*alive;
            double billed=alive*c.rank[r].up*days*c.dailyMult;
            l.food+=u.food*billed;l.gold+=u.gold*billed;l.faith+=u.faith*billed;
            l.steel+=u.steel*billed;l.oil+=u.oil*billed;
            // 同兵种各阶/伤员按人数占比分配，因此每人压力相同，再除各自 HP 桶。
            // 从重到轻更新，保证本轮新伤员不被同一事件二次抽样。
            if(!pressure)continue;
            for(int s=S-1;s>=0;s--)if(g.n[r][s]){
                double p=min(0.35,-expm1(-pressure/(u.hp*c.rank[r].hp*c.hpRatio[s])));
                int lethal=casualty.bin(g.n[r][s],p);
                if(!lethal)continue;
                g.n[r][s]-=lethal;
                int wounded=s==3?0:injury.bin(lethal,min(1.,u.surv+c.rank[r].surv));
                if(wounded){
                    // 健康候选按60/30/10；再伤只恶化。昏迷再次成为候选即永久阵亡。
                    int light=s==0?injury.bin(wounded,0.6):0;
                    int heavy=s<=1?injury.bin(wounded-light,s==0?0.75:0.9):0;
                    g.n[r][1]+=light;g.n[r][2]+=heavy;g.n[r][3]+=wounded-light-heavy;
                }
                if(round==1&&s==0)l.firstLost+=lethal;
            }
        }
    }
    refresh(a);
    int frontHealthy=0;
    for(int j=0;j<a.ng;j++)if(c.u[a.g[j].id].atk)
        for(int r=0;r<a.g[j].nr;r++)frontHealthy+=a.g[j].n[r][0];
    if(!frontHealthy&&a.healthy)l.emergency++;
    fillFront(a);
}
void runTrial(int trial) {
    const array<double,6> before[2]={stat.side[0].moments(),stat.side[1].moments()};
    Rng seeder{c.seed+UINT64_C(0x632be59bd9b4e019)*uint64_t(trial)};
    Rng hits{seeder.next()},casualty{seeder.next()},injury{seeder.next()};
    Side a[2]={c.templateSide[0],c.templateSide[1]};
    double days=c.ticks/c.ticksSec/c.secondsDay;
    int outcome=3,round=1;
    for(;round<=T;round++){
        fire(a[0],a[1],0,round,hits,days);fire(a[1],a[0],1,round,hits,days);
        resolve(a[0],0,round,casualty,injury,days);resolve(a[1],1,round,casualty,injury,days);
        if(round==1&&!a[1].healthy)stat.firstDefenseGone++;
        if(!a[0].healthy||!a[1].healthy){outcome=a[0].healthy?0:(a[1].healthy?1:2);break;}
    }
    round=min(round,T);stat.wins[outcome]++;stat.hist[round]++;stat.sumRounds+=round;
    if(round==1)stat.firstEnd++;
    double deadSide[2]{};
    for(int side=0;side<2;side++){
        auto& l=stat.side[side];l.fill+=a[side].fill;
        for(int j=0;j<a[side].ng;j++){
            auto& g=a[side].g[j];int remain[S]{};
            for(int r=0;r<g.nr;r++){remain[0]+=g.rear[r];for(int s=0;s<S;s++)remain[s]+=g.n[r][s];}
            auto& us=l.unit[g.id];
            int survivors=accumulate(remain,remain+S,0),dead=g.initial-survivors;
            assert(dead>=0&&remain[0]>=0);
            // 保留失败方伤员清算前、后的两个口径；平局及超时不执行失败方清算。
            us[7]+=dead;
            for(int s=1;s<S;s++){
                us[s+1]+=remain[s];
                if(outcome==1-side){dead+=remain[s];remain[s]=0;}
            }
            int inj=remain[1]+remain[2]+remain[3];us[0]+=dead;us[1]+=inj;us[5]+=remain[0];
            assert(dead+inj+remain[0]==g.initial);
            l.dead+=dead;l.inj+=inj;deadSide[side]+=dead;
        }
    }
    for(int side=0;side<2;side++)
        stat.side[side].knowledge+=deadSide[1-side]*(outcome==side?c.victoryMult:1)*c.knowledgeBase;
    for(int s=0;s<2;s++){
        auto after=stat.side[s].moments();
        for(int k=0;k<6;k++){
            double change=after[k]-before[s][k];stat.side[s].squared[k]+=change*change;
        }
    }
}
void selfTest(){
    // 构造没有业务含义的最小输入，以解析结果验证溢出、支付、同步发起和战壕击穿。
    Side b{};b.ng=3;
    for(int j=0;j<3;j++){b.g[j].id=j;b.g[j].alive=(j+1)*10;}
    auto sh=getShares(b,0);
    assert(abs(sh.v[0]-1./6)<1e-12); // 全零权重退回目标人数
    c.weight[0][0]=1;
    sh=getShares(b,0);assert(abs(sh.v[0]-.85)<1e-12&&abs(sh.v[1]-.06)<1e-12&&abs(sh.v[2]-.09)<1e-12);
    for(int n=1;n<101;n++){
        auto allocation=split(sh,n);assert(accumulate(allocation.begin(),allocation.end(),0)==n);
        if(n>1)assert(*max_element(allocation.begin(),allocation.end())<=floor(.85*n));
    }
    b.g[0].alive=0;b.g[1].alive=0;sh=getShares(b,0);
    assert(sh.k==1&&sh.idx[0]==2&&split(sh,7)[0]==7);
    c.cap=100;c.ammoMult=1;c.terrainDef=1;c.fixed=1;c.baseHit=0;c.rank[0]={1,1,0,1};
    c.injuryAtk[0]=1;c.hpRatio[0]=1;c.counter[0][0]=1;
    c.u[0]={5,1000,2,1,1,0,0,0,0,0,0,1,1};
    Side a{};a.ng=1;a.g[0].n[0][0]=4;a.ammo=5;refresh(a);b=a;
    Rng hit{123},casualty{456},inj{789};
    fire(a,b,0,1,hit,.1);
    assert(a.ammo==1&&stat.side[0].shots==2&&stat.side[0].hits==0&&b.g[0].damage==0);
    c.baseHit=1;a.ammo=b.ammo=8;
    fire(a,b,0,1,hit,.1);fire(b,a,1,1,hit,.1);
    assert(a.g[0].damage==20&&b.g[0].damage==20&&a.g[0].alive==4&&b.g[0].alive==4);
    b.trench=18;b.g[0].damage=1000;
    resolve(b,1,1,casualty,inj,.1);
    assert(b.trench==0&&abs(stat.side[1].unit[0][6]-970)<1e-10);
    Rng deterministic{123};assert(deterministic.bin(100,0)==0&&deterministic.bin(100,1)==100);
    cout<<"通过：零权重/归零/单目标/封顶溢出/整数守恒/限弹落空/同步攻击/击穿回流。\n";
}
int main(int argc,char** argv){
    if(argc==2&&string(argv[1])=="--self-test"){selfTest();return 0;}
    cin>>c.trials>>c.seed>>c.cap>>c.ticks>>c.ammoMult>>c.dailyMult>>c.terrainDef>>c.secondsDay>>c.ticksSec
       >>c.fatigueSide>>c.fatigueDays>>c.fatiguePenalty>>c.baseHit;
    cin>>c.inf>>c.mg>>c.fixed>>c.aux>>c.morale>>c.hit>>c.offFood>>c.offGold>>c.aura>>c.infAtkBonus>>c.knowledgeBase>>c.victoryMult;
    for(double& x:c.hpRatio)cin>>x;
    for(double& x:c.injuryAtk)cin>>x;
    int n;cin>>n;assert(n<=N);
    for(int i=0;i<n;i++){auto& u=c.u[i];cin>>u.atk>>u.hp>>u.ammo>>u.cap>>u.taken>>u.surv>>u.food>>u.gold>>u.faith>>u.steel>>u.oil>>u.cycle>>u.immune;}
    for(int i=0;i<n;i++)for(int j=0;j<n;j++)cin>>c.weight[i][j]>>c.counter[i][j];
    for(auto& r:c.rank)cin>>r.atk>>r.hp>>r.surv>>r.up;
    for(auto& a:c.templateSide){
        cin>>a.ng>>a.off>>a.ammo>>a.fort;assert(a.ng<G);
        for(int j=0;j<a.ng;j++){
            auto& g=a.g[j];cin>>g.id;for(int r=0;r<R;r++){cin>>g.rear[r];if(g.rear[r])g.nr=r+1;g.initial+=g.rear[r];}
            a.initial+=g.initial;
        }
        fillFront(a);a.fill=0;
        for(int j=0;j<a.ng;j++)if(a.g[j].id==c.aux&&a.g[j].alive)
            a.trench=min(3000,500+100*a.g[j].alive);
        a.trenchInitial=a.trench;
    }
    assert(cin&&c.trials>0);
    for(int t=0;t<c.trials;t++)runTrial(t);
    cout<<setprecision(15);
    cout<<"W";for(auto x:stat.wins)cout<<' '<<x;
    cout<<' '<<stat.firstEnd<<' '<<stat.firstDefenseGone<<' '<<stat.sumRounds<<'\n';
    cout<<"H";for(int i=1;i<=T;i++)if(stat.hist[i])cout<<' '<<i<<' '<<stat.hist[i];cout<<'\n';
    for(int s=0;s<2;s++){
        auto& l=stat.side[s];
        cout<<"L "<<s;for(double x:{l.shots,l.hits,l.ammo,l.days,l.food,l.gold,l.faith,l.dead,l.inj,l.knowledge,l.firstLost,l.trenchDmg,l.trenchRounds,l.fortDmg,l.fill,l.steel,l.oil,l.emergency})cout<<' '<<x;
        cout<<'\n';
        cout<<"V "<<s;for(double x:l.squared)cout<<' '<<x;cout<<'\n';
        for(int j=0;j<c.templateSide[s].ng;j++){
            int id=c.templateSide[s].g[j].id;cout<<"U "<<s<<' '<<id;for(double x:l.unit[id])cout<<' '<<x;cout<<'\n';
        }
        for(int i=0;i<n;i++)for(int j=0;j<n;j++)if(l.alloc[i][j])
            cout<<"A "<<s<<' '<<i<<' '<<j<<' '<<l.alloc[i][j]<<' '<<l.first[i][j]<<' '<<l.dmg[i][j]<<'\n';
    }
}
