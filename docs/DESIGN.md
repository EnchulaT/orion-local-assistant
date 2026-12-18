# Why Orión is built this way

**English** · [Español](DESIGN.es.md)

## Where it came from

One day on YouTube I found a video by [brenpoly](https://github.com/brenpoly) where he used a Raspberry Pi to build an AI assistant with very limited resources. AI has always caught my attention, but on a computer like mine (integrated graphics, not much memory) running a model that is actually useful seemed impossible. That is why it impressed me so much: not only did he run an AI on such a limited machine, he built a pipeline that takes your voice and answers almost instantly.

I knew I wanted to build it too, but I didn't have the money for a Raspberry Pi, so I started porting it to my computer. It was hard, but I got a version working. My knowledge was limited (I'm in my third semester of systems engineering), so instead of letting the project die, I decided to use Claude to improve it. At first on the free plan, connected to my computer over SSH through an MCP server; the limits ran out fast and I could only move a little each week. Soon I was reading GitHub repos and watching videos about small models and pipelines like mine to see how to make it better.

## What I want it for

I am very absent-minded. Calendars don't work for me: I forget to add the reminders, and even when I do, nothing guarantees that the little notification will get me to do the thing. Having Orión tell me out loud what I forgot, when I'm at the computer, is a lifesaver.

Then came the rest: helping me check problems on my home server, turning on the TV, playing music, like an Alexa or a Gemini. And the best part is that it runs in my house: nobody can take it away, restrict it or put it behind a paywall. I don't pay anyone and I don't sell my data to anyone. Gemini is a great cloud assistant, but nothing beats having something that is yours.

I do it for people like me: people who want to run AI on the computer they already have, who want their own Jarvis that is actually useful and not just decoration, without handing their data to billion-dollar companies. That is also why it is customizable: the idea is that anyone can build their own Orión for whatever they need.

## The budget: 8 GB of RAM, no GPU

My laptop has 24 GB of RAM. If the assistant uses at most 8 GB, I have enough left to use the rest of my system normally. Also, the smaller the assistant, the more people can use it: most laptops today ship with 16 GB, so that would be enough. Today the whole system peaks at 2.9 GiB ([measurement](../benchmarks/results/extremo_a_extremo.md)).

## What I removed, and why

- **The BMO character.** I wanted to keep it. I spent weeks trying to train a voice that sounded like BMO and designing an interface, and I didn't like the results. I lost all motivation, so I decided to throw it all away and design something myself, which, funnily enough, reflects the project's intent better.
- **Camera vision.** My laptop's camera is very bad: I can't use it or even test with it yet. It isn't worth keeping something I can't use at all.
- **Ollama.** After several benchmarks, llama.cpp with Vulkan turned out to be the fastest way to run these models on my laptop ([CPU](../benchmarks/results/llm_cpu.md), [Vulkan](../benchmarks/results/llm_vulkan.md)).
- **Audio-to-audio models.** I first thought of something like Gemini Live: a model that takes audio in and answers with audio, no transcription. Without a GPU I realized that was impossible, so I switched to a pipeline: speech-to-text, LLM, text-to-speech.

## Why three models instead of one

I started with **Granite 4.1 3B** (IBM). In my benchmarks it was the best at picking tools, it was fast and it answered quite well. I tried a lot of models: the Qwen models were the most disappointing at tool calling and very slow, and Google's were too. Granite came out of nowhere and was almost perfect; its only mistake was firing the web search when you asked for the capital of France, which isn't even that bad.

But for conversation, or for serious things like checking my system or writing code, it fell short. So I added a **worker**: a stronger model that wakes up only when it is needed.

While training the wake word I discovered **routers**: small models whose only job is to decide which tool to use. That lets me use a different model, without tools, for **chat**, and tool mistakes drop a lot. If the new models I'm testing don't work out, I may go back to Granite.

## Why shortcuts come before the LLM

1–3B models pick tools poorly. Common commands ("open Spotify", "set a timer") are caught first by a deterministic rule that answers in milliseconds and doesn't make mistakes; only what doesn't match goes to the router.

## How I work

1. **Research:** I look for inspiration in repos, YouTube videos and social media. Going for a walk helps too.
2. **Pick what to improve:** a new model, the wake-word head, the pipeline, context handling, the inference engine…
3. **Plan with Claude:** we pin down exactly what will change and which specific tests mark the task as done.
4. **Measure:** benchmarks and real tests with my voice, in my house.
5. **I decide:** I analyze the results and each model's outputs, try the product and give the agent feedback: what doesn't work, what I don't like and why. Then we figure out how to fix it, and repeat until there is real progress.

Claude doesn't propose much on its own, and sometimes it does things wrong or not the way I like. Many times I've had to correct how it solves a problem or how it approaches it before it made a bigger mistake. It is a very good tool, but it takes some knowledge to use it to its full potential.
