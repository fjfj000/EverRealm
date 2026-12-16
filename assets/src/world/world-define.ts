export const WorldConfig = {
    /**
     * 当前用户倍速，只影响之后的游戏时间。
     * 运行中改 WorldClock.TimeSpeed。不能用它把累计真实时间乘回去得到累计游戏时间。
     */
    TimeSpeed: 1,
    /**
     * 固定倍率。1 真实秒在 1 倍速下推进多少游戏秒。用户不改这个值。
     * 全局统一时间基准：1 游戏日（86,400 游戏秒）= 2 真实秒，故 1 真实秒 = 43,200 游戏秒（0.5 游戏日）。
     */
    TickRate: 43200,
    /** 世界最小时间步长，单位秒。 */
    Step: 60,
};

export type TWorldConfig = typeof WorldConfig;
