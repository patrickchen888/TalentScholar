"""Bounded topic expansion for public research. No person filters or model calls."""
import re
from .discovery import norm

# Order matches the 18 recruiting directions. Primary family is for grouping only.
DIRECTIONS=[
 ('AI Infra','推理服务',r'大模型推理|推理框架|推理服务|模型服务化|llm inference|model serving|vllm|sglang|kv cache|prefill','LLM serving continuous batching','LLM inference KV cache'),
 ('AI Infra','GPU 算子',r'gpu\s*算子|算子优化|gpu kernel|cuda|triton|flashattention','GPU kernel optimization','Triton CUDA tensor cores'),
 ('AI Infra','分布式训练',r'分布式训练|distributed training|megatron|fsdp|张量并行','distributed training tensor parallelism','large model pipeline parallelism'),
 ('AI Infra','训练算子与低精度计算',r'低精度|训练算子|training kernel|low.precision computing|fp8|fp4','low precision training kernels','FP8 mixed precision training'),
 ('AI Infra','强化学习训练基础设施',r'强化学习训练|强化学习基础设施|rl infra|verl|rollout|rlhf systems','RLHF training infrastructure','distributed reinforcement learning rollout'),
 ('AI Infra','异构加速器性能',r'tpu|trainium|异构硬件性能|accelerator performance','accelerator performance optimization','TPU performance profiling'),
 ('AI Infra','AI 编译器',r'异构硬件编译|编译器|(?:ai|ml) compiler|mlir|xla|tvm','machine learning compiler','tensor compiler optimization'),
 ('AI Infra','分布式调度',r'分布式计算|分布式系统|资源调度|distributed systems|compute scheduling|集群调度','GPU cluster scheduling','distributed resource scheduling'),
 ('Agent Engineering','Agent 基础设施',r'agent\s*(?:infra|runtime|基础设施)|沙箱执行|sandbox|执行框架','agent execution sandbox','LLM agent runtime'),
 ('Cloud & Hardware Engineering','AI SRE',r'sre|aiops|智能运维|平台可靠性','AIOps root cause analysis','cloud incident diagnosis'),
 ('Cloud & Hardware Engineering','云计算与容器',r'kubernetes|k8s|cloud infra|容器基础设施|云计算|云平台','Kubernetes resource scheduling','cloud container orchestration'),
 ('Embodied AI','模型压缩与端侧',r'量化|模型压缩|端侧|model compression|edge inference|quantization','model compression quantization','on device inference'),
 ('Embodied AI','具身与世界模型',r'具身|世界模型|vla|world models?|vision language action','vision language action robotics','embodied world models'),
 ('AI Research & Algorithm','多模态与视频生成',r'多模态|视频生成|multimodal|video generation','multimodal video generation','video diffusion transformer'),
 ('AI Research & Algorithm','LLM 与 Agent 后训练',r'后训练|post.training|grpo|rlvr|dpo','LLM post training','agent reinforcement learning'),
 ('Agent Engineering','应用与交付',r'应用解决方案|applied ai|fde|solution architecture|应用落地','applied AI systems','production AI deployment'),
 ('Cloud & Hardware Engineering','芯片设计',r'芯片|rtl|微架构|microarchitecture','RTL design verification','processor microarchitecture'),
 ('Cloud & Hardware Engineering','DevOps 与企业 IT',r'devops|企业 it|it infrastructure|持续部署','DevOps continuous deployment','IT infrastructure automation'),
]

def expand(text,queries):
    # Keep the model's specific alternatives first. Never broaden an explicit restriction.
    s=' '.join(text.casefold().replace('-',' ').split())
    matched=[d for d in DIRECTIONS if re.search('(?<![a-z0-9])(?:'+d[2]+')(?![a-z0-9])',s)]
    extra=[d[3] for d in matched]+[d[4] for d in matched]
    if not matched and re.search(r'(?<![a-z])(?:ai\s*)?infra(?![a-z])|训推|基础设施',s):
        extra=['LLM serving inference','distributed training systems','GPU kernel optimization']
    if re.search(r'限定|只要|必须|只找|仅限|只看|\bonly\b|专门|不要|排除|不含|不考虑|不看',s) and queries:return queries
    if 'trainium' in s:extra=['Trainium accelerator performance']
    for q in extra:
        if len(queries)>=3:break
        if not any(norm(v)==norm(q) for v in queries):queries.append(q)
    return queries

def requested(text):
    # Only explicit quantities of people. Years, amounts, paper counts and batch size do not count.
    text=re.sub(r'一个人都没|一个人也没|一人多址|每人一个|同一个人|同一人|一个人的|每一个人|一人多个','',text)
    matches=list(re.finditer(r'(?<![0-9])([0-9]{1,3}|[一二两三四五六七八九十]{1,3})\s*(?:名|位|人|个\s*(?=人|做|研究|候选|学者|工程师|从事|搞|负责|[a-zA-Z]))(?!都没|也没)',text,re.I))
    if not matches:return 0
    match=matches[-1]
    v=match[1].replace('两','二')
    def number(t):return '零一二三四五六七八九'.find(t)
    if v.isdigit():return int(v)
    if v=='十':return 10
    if re.fullmatch('[一二三四五六七八九]?十[一二三四五六七八九]?',v):
        a,b=v.split('十')
        return (number(a) if a else 1)*10+(number(b) if b else 0)
    return max(0,number(v)) if len(v)==1 else 0
