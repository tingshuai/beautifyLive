# Platform access research

Reviewed 2026-12-12 against platform documentation available publicly. This is an integration feasibility check, not legal advice or permission to access an account. Do not scrape web clients, replay private protocols, or infer capabilities from third-party connectors.

| Platform | Official access found | AI / content conditions and limits | Current decision |
| --- | --- | --- | --- |
| YouTube | YouTube Data API exposes live-chat reads via `liveChatMessages.list` and a server-streaming `streamList`. Public chat can be read with an API key or OAuth; private/member-only chat requires OAuth. Quotas and the broadcast's `liveChatId` apply. | YouTube requires disclosure for realistic AI-generated or meaningfully altered content. The current app's visible AI label is a useful baseline but does not itself perform YouTube Studio's disclosure step. | Implemented an official `list`-based polling adapter. It drops the initial recent-history page, follows the official polling interval, normalizes chat/Super Chat/Super Sticker/member events, and deduplicates message IDs. Live access still needs an authorized Google API key and active `liveChatId`; restricted chat OAuth is not implemented. |
| Douyin | Official Live Mini-Play APIs include comment, gift and like event capabilities, but the developer must register an application, submit the play for review, request the needed capabilities, and configure which events are delivered. Gift and comment controls are described for the approved interaction tool. | Official rules require visible AI identification in relevant content. E-commerce guidance requires the creator to be real-name verified, the virtual host to be registered and reviewed, and the creator to retain responsibility. The platform also assesses virtual-host interaction/idle-play designs; platform approval must be confirmed for this specific use. | Feasible only as an approved Douyin Live Mini-Play/interaction-tool integration. No generic room listener or account permission is assumed. |
| Kuaishou | Official Open Platform publishes Live APIs and a separate Live Small Play callback for interaction events; its docs warn that comment/like/gift callback messages are not guaranteed to arrive in viewer-operation order. | The developer agreement prohibits unauthorized automated collection and limits platform data to its approved use. The exact AI virtual-host and unattended-run rules must be checked for the approved account/product path. | Potential approved small-play integration. Obtain the registered app/callback scope and written product approval before implementation. |
| TikTok | The public developer documentation reviewed did not expose a general-purpose real-time LIVE chat/gift event API. Developer apps go through review; this is not equivalent to access to LIVE events. | Account/LIVE eligibility and content rules still apply. No third-party WebCast protocol library is treated as an authorized source. | Keep simulator. Use a documented official partner/event interface only if TikTok grants one for this account and use case. |
| Xiaohongshu | Public Open Platform materials reviewed describe share, account and commerce APIs; the general sharing platform currently reports that new access is paused. No general LIVE comments/gifts event interface was found in the public API catalog reviewed. | Live service and gifts are subject to account eligibility and platform terms. Separate open-platform API access does not imply permission to read livestream events or to run an unattended synthetic host. | Keep simulator unless an approved commerce/live partner channel grants the needed event scope. |

## Delivery boundary

The application accepts normalized events from its local simulator and has a registered YouTube Data API adapter. No platform credential is currently configured, so it reports unconfigured and does not poll. The live API path uses stable message IDs and passes verified source events through the same schema validation, memory, allowlisted action scheduler, decision provider and TTS selection. Douyin and Kuaishou still require reviewed app/play enrollment; TikTok and Xiaohongshu need a newly granted official event route. Public streaming output remains under operator control. Do not start a platform broadcast until the account's live permission, AI-host approval, disclosure requirements and event-source scope have been verified.

## Official references

- [YouTube LiveChatMessages list and streamList](https://developers.google.com/youtube/data/reference/rest/v3/liveChatMessages/list)
- [YouTube AI disclosure guidance](https://support.google.com/youtube/answer/14328491?hl=en)
- [Douyin Live Mini-Play access and event configuration](https://developer.open-douyin.com/docs/resource/zh-CN/interaction/introduction/zn/toybox-start)
- [Douyin Live Mini-Play virtual-host FAQ](https://developer.open-douyin.com/docs/resource/zh-CN/interaction/introduction/zn/FAQ)
- [Douyin AI-generated and virtual-host rules](https://school.jinritemai.com/doudian/web/articlev0/aHooVvFJN8bq)
- [Kuaishou Open Platform live and small-play APIs](https://open.kuaishou.com/platform/openApi?menu=64)
- [Kuaishou small-play callback ordering caveat](https://open.kuaishou.com/miniPlayDocs/technologyrelated/Affiliatedability/basicability/localdevelopment.html)
- [Kuaishou Open Platform developer agreement](https://open.kuaishou.com/platform/protocol)
- [TikTok for Developers review guidance](https://developers.tiktok.com/doc/search?q=live)
- [Xiaohongshu Share Open Platform access status](https://agora.xiaohongshu.com/)
- [Xiaohongshu Open Platform API categories](https://open.xiaohongshu.com/document/developer/file/33)
